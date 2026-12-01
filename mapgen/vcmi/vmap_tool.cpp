// 2026-11-21 · Claude：mapgen → VCMI .vmap 的引擎侧小工具（不改引擎，链接 build-sdl3 的 libvcmi）。
// 2026-11-26 · Claude：第七轮——两层地图（地下层 + 地下通道配对）、船坞 + 船、按坐船和地下通道计算连通。
//
//   vmap_tool build SPEC.json OUT.vmap LOG.txt   按 Python 导出的规格建图并保存
//   vmap_tool check MAP.vmap LOG.txt [mod ...]   用 CMapService 读回地图，输出 JSON 摘要
//
// 必须在含 config/、Mods/ 的目录（build-sdl3/bin）里运行，原版数据由 HOME 下的 vcmi 目录提供。
// 地形视图、过渡边、道路图块、物件模板、障碍物都交给引擎自己的编辑操作生成，与地图编辑器一致。
#include "Global.h"
#include "lib/GameLibrary.h"
#include "lib/CConsoleHandler.h"
#include "lib/CRandomGenerator.h"
#include "lib/logging/CBasicLogConfigurator.h"
#include "lib/json/JsonNode.h"
#include "lib/mapping/CMap.h"
#include "lib/mapping/CMapEditManager.h"
#include "lib/mapping/CMapService.h"
#include "lib/mapping/MapFormat.h"
#include "lib/mapping/ObstacleProxy.h"
#include "lib/mapObjectConstructors/AObjectTypeHandler.h"
#include "lib/mapObjectConstructors/CObjectClassesHandler.h"
#include "lib/mapObjects/CGCreature.h"
#include "lib/mapObjects/CGHeroInstance.h"
#include "lib/mapObjects/CGResource.h"
#include "lib/mapObjects/CGTownInstance.h"
#include "lib/mapObjects/MiscObjects.h"
#include "lib/mapObjects/ObjectTemplate.h"
#include "lib/mapObjects/army/CStackInstance.h"
#include "lib/modding/IdentifierStorage.h"
#include "lib/modding/ModScope.h"
#include "lib/serializer/JsonDeserializer.h"
#include "lib/spells/CSpellHandler.h"
#include "lib/texts/MetaString.h"
#include "lib/CCreatureHandler.h"
#include "lib/entities/faction/CTownHandler.h"
#include <fstream>
#include <iostream>
#include <deque>

namespace
{
JsonNode readJsonFile(const std::string & path)
{
	std::ifstream stream(path, std::ios::binary);
	if(!stream)
		throw std::runtime_error("Cannot open " + path);
	std::string text((std::istreambuf_iterator<char>(stream)), {});
	return JsonNode(text.data(), text.size(), path);
}

int3 cellOf(const JsonNode & node)
{
	const auto & v = node.Vector();
	int z = v.size() > 2 ? static_cast<int>(v.at(2).Integer()) : 0;
	return int3(static_cast<int>(v.at(0).Integer()), static_cast<int>(v.at(1).Integer()), z);
}

// 船坞出船位置：与引擎 CGShipyard::getOutOffsets 同顺序，取第一个“水面、没被挡住”的格
const std::vector<int3> SHIPYARD_OUT = {
	{-2, 0, 0}, {+2, 0, 0}, {-2, 1, 0}, {+2, 1, 0}, {-1, 1, 0}, {+1, 1, 0}, {0, 1, 0},
	{-2, -1, 0}, {+2, -1, 0}, {-1, -1, 0}, {+1, -1, 0}, {0, -1, 0},
};

// 两层地图上按“步行 + 坐船 + 地下通道”的走法做广度优先搜索。
// land(i)：陆地可走；water(i)：水面；boat(i)：可以登船的水格（船所在格）；links：瞬移（地下通道两端）。
// 规则：陆地 → 陆地；陆地 → 相邻的登船格；水 → 水；水 → 可走的陆地（上岸）；站在通道一端可到另一端。
struct Walker
{
	int w = 0, h = 0, levels = 1;
	int size() const { return w * h * levels; }
	int idx(const int3 & p) const { return (p.z * h + p.y) * w + p.x; }
	int3 pos(int i) const { return int3(i % w, (i / w) % h, i / (w * h)); }

	template<typename Land, typename Water, typename Boat>
	void run(std::vector<int> & mark, int stamp, std::vector<int> & q, const Land & land, const Water & water,
			 const Boat & boat, const std::map<int, int> & links) const
	{
		for(size_t head = 0; head < q.size(); head++)
		{
			int cur = q[head];
			int3 c = pos(cur);
			bool onWater = water(cur);
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
				{
					int nx = c.x + dx, ny = c.y + dy;
					if((!dx && !dy) || nx < 0 || ny < 0 || nx >= w || ny >= h)
						continue;
					int ni = (c.z * h + ny) * w + nx;
					if(mark[ni] == stamp)
						continue;
					bool ok = water(ni) ? (onWater || boat(ni)) : land(ni);
					if(ok)
					{
						mark[ni] = stamp;
						q.push_back(ni);
					}
				}
			// 通道另一端：到达即站在那个物件上（物件本身占着格也算到达），再从那里往四周走
			auto it = links.find(cur);
			if(it != links.end() && mark[it->second] != stamp)
			{
				mark[it->second] = stamp;
				q.push_back(it->second);
			}
		}
	}
};

std::optional<si32> identifier(const std::string & type, const std::string & name)
{
	return LIBRARY->identifiers()->getIdentifier(ModScope::scopeGame(), type, name, true);
}

si32 requireId(const std::string & type, const std::string & name)
{
	auto id = identifier(type, name);
	if(!id)
		throw std::runtime_error("Unknown " + type + ": " + name);
	return *id;
}

struct Builder
{
	JsonNode spec;
	std::unique_ptr<CMap> map;
	CRandomGenerator rng;
	std::set<int3> keepFree;     // 关口通道、中枢走廊、已放物件的访问邻格：物件阻挡格不能压上去
	std::set<int3> roadCells;    // 道路：一般也不能压，城镇在最后一轮可以压
	bool allowRoad = false;      // 当前这一轮是否允许压道路
	std::set<int3> obstacleCells;// 之后铺障碍物的格：物件的可访问邻格不能指望它们
	std::set<int3> reservedVisit;// 已放物件的访问格
	JsonNode report;
	int warnings = 0;
	std::map<std::string, std::shared_ptr<CGObjectInstance>> placedById;
	std::map<std::string, std::vector<int3>> accessById;
	std::vector<int3> requiredAccess; // 已放物件的访问邻格，后放的物件不能把它们和主城隔开
	std::vector<std::string> requiredZone; // requiredAccess 每格所属物件的分区（B0…、Z0…、C）
	std::vector<std::string> rootZone;     // roots 每个起点是哪个出生区的主城
	std::vector<std::vector<int3>> rootAccess; // 每座主城格周围 8 格（单独出发时一起作起点）
	std::string curZone;                   // 当前在放的物件的分区
	std::string spec_id;                   // 当前在放的物件 id（调试输出用）
	std::vector<std::vector<char>> rootReach; // [主城][requiredAccess 序号]：上一件物件放下后这座主城单独走得到的本出生区格
	bool rootReachStale = true;               // 放了新物件后要重算 rootReach
	bool everyRoot = false;           // 当前物件要求每座主城单独出发走得到本出生区（spec 的 everyRoot，渡口之后的物件）
	std::vector<int3> roots;          // 连通检查的起点：各家主城的访问邻格（多块大陆时各家主城彼此走不到，每座主城都是起点）

	// 连通检查：walkBase 为当前可走格位图（放下物件后整图重算一次），候选物件只在位图上临时盖掉自己的阻挡格
	std::vector<char> walkBase;
	std::vector<char> waterBase;           // 水面格
	std::set<int3> boatTiles;              // 已放的船所在格（可登船）
	std::map<int, int> links;              // 已放好的地下通道两端
	std::map<std::string, int3> gateVisit; // 地下通道物件 id → 访问格
	std::vector<int> bfsMark;
	int bfsStamp = 0;

	Walker walker() const { Walker wk; wk.w = map->width; wk.h = map->height; wk.levels = map->levels(); return wk; }
	int idx(const int3 & p) const { return walker().idx(p); }

	void rebuildWalk()
	{
		int n = walker().size();
		walkBase.assign(n, 0);
		waterBase.assign(n, 0);
		for(int z = 0; z < map->levels(); z++)
		for(int y = 0; y < map->height; y++)
			for(int x = 0; x < map->width; x++)
			{
				int3 p(x, y, z);
				if(obstacleCells.count(p))
					continue;
				const auto & t = map->getTile(p);
				if(t.isWater())
				{
					waterBase[idx(p)] = !t.blocked() || t.visitable();   // 水面上有挡路的物件就不能走（船所在格可以）
					continue;
				}
				if(!t.entrableTerrain(true, false))
					continue;
				bool ok = true;
				for(const auto & id : t.blockingObjects)
				{
					auto o = map->getObject(id);
					// 怪物整格可“打过去”；关隘只有访问格能通过，墙格不行
					// 地下通道的访问格：走进去就到另一端
					bool through = o->ID == Obj::MONSTER
						|| ((o->ID == Obj::GARRISON || o->ID == Obj::GARRISON2 || o->ID == Obj::SUBTERRANEAN_GATE)
							&& o->visitablePos() == p);
					if(!through)
						ok = false;
				}
				walkBase[idx(p)] = ok;
			}
	}

	// 从 from 出发走一遍（不走 extra 格），结果留在 bfsMark == bfsStamp；起点都不可走时返回 false
	bool walkFrom(const std::vector<int3> & from, const std::vector<int3> & extra, bool useBoats)
	{
		if(walkBase.empty())
			rebuildWalk();
		Walker wk = walker();
		int n = wk.size();
		if(static_cast<int>(bfsMark.size()) != n)
			bfsMark.assign(n, 0);
		std::vector<char> walk = walkBase;
		std::vector<char> water = waterBase;      // 物件墙格压在水上时也会堵住水道
		for(const auto & p : extra)
			if(inMap(p))
				walk[idx(p)] = water[idx(p)] = 0;
		std::set<int> boats;
		if(useBoats)
			for(const auto & b : boatTiles)
				boats.insert(idx(b));
		bfsStamp++;
		std::vector<int> q;
		q.reserve(n);
		for(const auto & root : from)
		{
			int r = idx(root);
			if(walk[r] && bfsMark[r] != bfsStamp)
			{
				q.push_back(r);
				bfsMark[r] = bfsStamp;
			}
		}
		if(q.empty())
			return false;
		wk.run(bfsMark, bfsStamp, q, [&](int i){ return walk[i] != 0; }, [&](int i){ return water[i] != 0; },
			   [&](int i){ return boats.count(i) > 0; }, links);
		return true;
	}

	bool reached(const int3 & p) const { return inMap(p) && bfsMark[idx(p)] == bfsStamp; }

	// 从各家主城出发（不走 extra），能否走到所有 requiredAccess 和 newAccess
	bool connected(const std::vector<int3> & extra, const std::vector<int3> & newAccess, bool useBoats = true)
	{
		if(roots.empty())
			return true;
		if(!walkFrom(roots, extra, useBoats))
			return false;
		if(useBoats)        // 只查陆路时（登船格）只看这次的新格，已登记的格里本来就有只能坐船到的
			for(const auto & p : requiredAccess)
				if(!reached(p))
					return false;
		for(const auto & p : newAccess)
			if(!reached(p))
				return false;
		// 渡口放完以后，每座主城单独出发：放这件物件之前走得到的本出生区访问格，放了之后仍要走得到；本出生区的新物件也要走得到。
		// 只从所有主城一起出发时，某家主城出口被后放的物件堵死查不出来（别家经关口照样走得到这家的物件；第九轮 seed 7 水 30% 两块大陆）。
		// 只比“放之前 / 放之后”：不要求单独走遍全图（这里的船只能从停船格登，跨大陆的路不完整，引擎读回检查按完整规则核对），
		// 也不追究放之前就走不到的格（如船坞占地把一段窄路堵死）
		if(everyRoot && useBoats && rootReachStale)
		{
			refreshRootReach();           // 放之前的状态（重算会覆盖 bfsMark，所以重算后再走一遍上面的检查也不需要：上面已通过）
			rootReachStale = false;
		}
		if(everyRoot && useBoats)
			for(size_t r = 0; r < roots.size(); r++)
			{
				if(!walkFrom(rootAccess[r], extra, true))
					return false;
				for(size_t i = 0; i < requiredAccess.size() && i < rootReach[r].size(); i++)
					if(rootReach[r][i] && !reached(requiredAccess[i]))
					{
						if(getenv("VMAP_TOOL_DEBUG"))      // 调试：哪座主城走不到原来走得到的格
							std::cerr << "cut root=" << rootZone[r] << " tile=" << requiredAccess[i].toString()
									  << " by " << spec_id << std::endl;
						return false;
					}
				if(curZone == rootZone[r])
					for(const auto & p : newAccess)
						if(!reached(p))
						{
							if(getenv("VMAP_TOOL_DEBUG"))
							{
								int cnt = 0;
								for(size_t k = 0; k < bfsMark.size(); k++)
									cnt += bfsMark[k] == bfsStamp;
								std::cerr << "newcut root=" << rootZone[r] << " access0=" << rootAccess[r].front().toString()
										  << " reachedTiles=" << cnt << " tile=" << p.toString() << " by " << spec_id << std::endl;
							}
							return false;
						}
			}
		return true;
	}

	// 放下一件物件后：记下每座主城单独出发走得到的本出生区访问格（供下一件物件的“放之前 / 放之后”比较）
	void refreshRootReach()
	{
		rootReach.resize(roots.size());
		for(size_t r = 0; r < roots.size(); r++)
		{
			rootReach[r].assign(requiredAccess.size(), 0);
			if(!walkFrom(rootAccess[r], {}, true))
				continue;
			for(size_t i = 0; i < requiredAccess.size(); i++)
				rootReach[r][i] = requiredZone[i] == rootZone[r] && reached(requiredAccess[i]);
		}
	}

	explicit Builder(JsonNode s) : spec(std::move(s)), rng(static_cast<int>(spec["seed"].Integer())) {}

	bool inMap(const int3 & p) const { return map->isInTheMap(p); }

	bool waterObject = false;          // 当前放的是水面物件（渡口兜底的船）：只认水面格；其余物件只认陆地

	bool tileFree(const int3 & p) const
	{
		if(!inMap(p))
			return false;
		const auto & t = map->getTile(p);
		return t.entrableTerrain(!waterObject, waterObject) && !t.blocked() && !t.visitable();
	}

	// 物件的阻挡格（墙）可以压在水上（水本来就过不去），只要没被别的物件占
	bool freeAny(const int3 & p) const
	{
		if(!inMap(p))
			return false;
		const auto & t = map->getTile(p);
		return t.entrableTerrain(true, true) && !t.blocked() && !t.visitable();
	}

	// 陆地上的空格（访问格、登船格用：英雄站的地方）
	bool landFree(const int3 & p) const
	{
		if(!inMap(p))
			return false;
		const auto & t = map->getTile(p);
		return t.entrableTerrain(true, false) && !t.blocked() && !t.visitable();
	}

	void warn(const std::string & msg)
	{
		warnings++;
		report["warnings"].Vector().emplace_back(msg);
	}

	void createMap()
	{
		int size = static_cast<int>(spec["size"].Integer());
		map = std::make_unique<CMap>(nullptr);
		map->version = EMapFormat::VCMI;
		map->creationDateTime = std::time(nullptr);
		map->width = size;
		map->height = size;
		map->mapLayers = {MapLayerId::SURFACE};
		if(spec["levels"].Integer() > 1)
			map->mapLayers.push_back(MapLayerId::UNDERGROUND);
		map->initTerrain();
		map->name = MetaString::createFromRawString(spec["name"].String());
		map->description = MetaString::createFromRawString(spec["description"].String());
		map->difficulty = EMapDifficulty::NORMAL;
	}

	void paintTerrain()
	{
		auto * edit = map->getEditManager();
		const auto & legend = spec["terrainLegend"].Struct();
		const auto & rows = spec["terrain"].Vector();
		std::map<std::string, std::vector<int3>> byTerrain;
		for(int y = 0; y < map->height; y++)
		{
			const auto & row = rows.at(y).String();
			for(int x = 0; x < map->width; x++)
				byTerrain[legend.at(std::string(1, row.at(x))).String()].push_back(int3(x, y, 0));
		}
		if(map->levels() > 1)
		{
			const auto & under = spec["undergroundTerrain"].Vector();
			for(int y = 0; y < map->height; y++)
			{
				const auto & row = under.at(y).String();
				for(int x = 0; x < map->width; x++)
					byTerrain[legend.at(std::string(1, row.at(x))).String()].push_back(int3(x, y, 1));
			}
		}
		// 先整图铺默认地形，再逐类覆盖，过渡边由 drawTerrain 自己算
		std::string base = spec["baseTerrain"].String();
		edit->getTerrainSelection().selectAll();
		edit->drawTerrain(TerrainId(requireId("terrain", base)), spec["decorationsPercentage"].Integer(), &rng);
		for(const auto & [name, cells] : byTerrain)
		{
			if(name == base)
				continue;
			edit->getTerrainSelection().clearSelection();
			for(const auto & p : cells)
				edit->getTerrainSelection().select(p);
			edit->drawTerrain(TerrainId(requireId("terrain", name)), spec["decorationsPercentage"].Integer(), &rng);
		}
		edit->getTerrainSelection().clearSelection();
		for(const auto & c : spec["roads"].Vector())
		{
			edit->getTerrainSelection().select(cellOf(c));
			roadCells.insert(cellOf(c));
		}
		if(!spec["roads"].Vector().empty())
			edit->drawRoad(RoadId(requireId("road", spec["roadType"].String())), &rng);
		edit->getTerrainSelection().clearSelection();
		// 河流贴图（mapgen 的浅滩：可走的陆地格上画河）
		for(const auto & c : spec["rivers"].Vector())
			edit->getTerrainSelection().select(cellOf(c));
		if(!spec["rivers"].Vector().empty())
			edit->drawRiver(RiverId(requireId("river", spec["riverType"].String())), &rng);
		edit->getTerrainSelection().clearSelection();
		for(const auto & c : spec["keepFree"].Vector())
			keepFree.insert(cellOf(c));
		for(const auto & c : spec["obstacleCells"].Vector())
			obstacleCells.insert(cellOf(c));
	}

	// 模板能否放在这里：阻挡格在图内、不压已有物件 / 保留格；访问格至少有一个可走的邻格可以访问
	bool fits(const ObjectTemplate & tmpl, const int3 & anchor, const int3 & visit, const JsonNode & needVisit, std::vector<int3> * access = nullptr) const
	{
		if(!inMap(anchor)) // 锚点（模板右下角）也要在图内
			return false;
		std::set<int3> own;
		for(int y = 0; y < static_cast<int>(tmpl.getHeight()); y++)
			for(int x = 0; x < static_cast<int>(tmpl.getWidth()); x++)
			{
				if(!tmpl.isBlockedAt(x, y) && !tmpl.isVisitableAt(x, y))
					continue;
				int3 p = anchor - int3(x, y, 0);
				if(!inMap(p) || !(p == visit ? tileFree(p) : freeAny(p)))   // 访问格按物件种类（陆 / 水），墙格水陆都行
					return false;
				if(p != visit && (keepFree.count(p) || reservedVisit.count(p) || (!allowRoad && roadCells.count(p))))
					return false;
				own.insert(p);
			}
		if(!tmpl.isVisitable())
			return true;
		if(needWater && !boatTileFor(visit, own))
			return false;
		auto canVisitFrom = [&](const int3 & n)
		{
			if(!inMap(n) || own.count(n) || obstacleCells.count(n) || !landFree(n))
				return false;
			return tmpl.isVisitableFrom(n.x - visit.x, n.y - visit.y);
		};
		// needVisit：若干组邻格，每组至少要有一格能访问（关口两侧都要能进）
		if(!needVisit.isNull() && !needVisit.Vector().empty())
		{
			for(const auto & group : needVisit.Vector())
			{
				std::optional<int3> found;
				for(const auto & c : group.Vector())
					if(!found && canVisitFrom(cellOf(c)))
						found = cellOf(c);
				if(!found)
					return false;
				if(access)
					access->push_back(*found);
			}
			return true;
		}
		// 优先选不在道路上的访问格作为保留通道，没有就用道路格
		std::optional<int3> best;
		for(int dy = -1; dy <= 1; dy++)
			for(int dx = -1; dx <= 1; dx++)
			{
				int3 n = visit + int3(dx, dy, 0);
				if((dx || dy) && canVisitFrom(n) && (!best || (roadCells.count(*best) && !roadCells.count(n))))
					best = n;
			}
		if(best && access)
			access->push_back(*best);
		return best.has_value();
	}

	int needWater = 0;                 // 当前物件是船坞：1 = 买船处紧挨出船格（优先），2 = 出船格旁有能走到的陆地（兜底）

	// 出船格旁边可走的陆地格（兜底规则用）
	std::vector<int3> boardNear(const int3 & boat, const std::set<int3> & own = {}) const
	{
		std::vector<int3> out;
		for(int dy = -1; dy <= 1; dy++)
			for(int dx = -1; dx <= 1; dx++)
			{
				int3 n = boat + int3(dx, dy, 0);
				if((dx || dy) && inMap(n) && !own.count(n) && !obstacleCells.count(n) && landFree(n))
					out.push_back(n);
			}
		return out;
	}

	// 船坞放在 visit 时的出船格（与引擎的顺序一致：第一个空水面）；own 为船坞自己的占地。
	// 出船格旁边必须有可走的陆地，否则船造出来也上不去
	std::optional<int3> boatTileFor(const int3 & visit, const std::set<int3> & own = {}) const
	{
		for(const auto & off : SHIPYARD_OUT)
		{
			int3 t = visit + off;
			if(!inMap(t) || own.count(t))
				continue;
			const auto & tile = map->getTile(t);
			if(!tile.isWater() || tile.blocked() || tile.visitable())
				continue;
			if(boardFrom(visit, t, own) || (needWater == 2 && !boardNear(t, own).empty()))
				return t;
			return std::nullopt;     // 引擎只会在这一格出船
		}
		return std::nullopt;
	}

	// 登船格：既能访问船坞（紧挨访问格、从下方或两侧）又紧挨出船格的可走陆地——英雄在这一格买船、上船，不用绕路
	std::optional<int3> boardFrom(const int3 & visit, const int3 & boat, const std::set<int3> & own = {}) const
	{
		for(int dy = 0; dy <= 1; dy++)
			for(int dx = -1; dx <= 1; dx++)
			{
				if(!dx && !dy)
					continue;
				int3 n = visit + int3(dx, dy, 0);
				if(!inMap(n) || own.count(n) || obstacleCells.count(n) || !landFree(n))
					continue;
				if(std::abs(n.x - boat.x) <= 1 && std::abs(n.y - boat.y) <= 1)
					return n;
			}
		return std::nullopt;
	}

	int creatureCount(const std::string & creature, double power) const
	{
		const auto * c = CreatureID(requireId("creature", creature)).toCreature();
		double k = spec["powerToAiValue"].Float();
		int count = static_cast<int>(std::lround(power * k / std::max(1, c->getAIValue())));
		return std::max(1, count);
	}

	void fillArmy(CArmedInstance * army, const JsonNode & stacks)
	{
		int slot = 0;
		for(const auto & s : stacks.Vector())
		{
			if(slot >= 7)
				break;
			std::string creature = s["creature"].String();
			int count = s["count"].isNull() ? creatureCount(creature, s["power"].Float()) : static_cast<int>(s["count"].Integer());
			army->putStack(SlotID(slot++), std::make_unique<CStackInstance>(map->cb, CreatureID(requireId("creature", creature)), count, false));
		}
	}

	PlayerColor color(const JsonNode & n) const
	{
		if(n.isNull() || n.String() == "neutral")
			return PlayerColor::NEUTRAL;
		return PlayerColor(static_cast<int>(PlayerColor::decode(n.String())));
	}

	// 按物件类型做与地图编辑器 Initializer 等价的初始化，再写入导出器给的参数
	void configure(const std::shared_ptr<CGObjectInstance> & obj, const JsonNode & cand)
	{
		const JsonNode & opt = cand["options"];
		if(auto town = std::dynamic_pointer_cast<CGTownInstance>(obj))
		{
			town->tempOwner = color(opt["owner"]);
			town->addBuilding(BuildingID::DEFAULT);
			town->addBuilding(BuildingID::TAVERN);
			if(opt["fort"].Bool())
				town->addBuilding(BuildingID::FORT);
			for(auto const & spellId : LIBRARY->spellh->getDefaultAllowed())
				town->possibleSpells.push_back(spellId);
			return;
		}
		if(auto creature = std::dynamic_pointer_cast<CGCreature>(obj))
		{
			creature->initialCharacter = CGCreature::Character::HOSTILE;
			std::string name = cand["subtype"].String();
			int count = opt["count"].isNull() ? creatureCount(name, opt["power"].Float()) : static_cast<int>(opt["count"].Integer());
			creature->putStack(SlotID(0), std::make_unique<CStackInstance>(map->cb, CreatureID(obj->subID), count, false));
			creature->neverFlees = opt["neverFlees"].Bool();
			return;
		}
		if(auto garrison = std::dynamic_pointer_cast<CGGarrison>(obj))
		{
			garrison->tempOwner = PlayerColor::NEUTRAL;
			garrison->removableUnits = true;
			fillArmy(garrison.get(), opt["army"]);
			return;
		}
		if(auto resource = std::dynamic_pointer_cast<CGResource>(obj))
		{
			if(!opt["amount"].isNull())
				resource->setAmount(static_cast<uint32_t>(opt["amount"].Integer()));
			return;
		}
		if(auto hero = std::dynamic_pointer_cast<CGHeroInstance>(obj))
		{
			hero->tempOwner = PlayerColor::NEUTRAL;
			hero->setHeroTypeName(opt["hero"].String());
			return;
		}
		if(auto dwelling = std::dynamic_pointer_cast<CGDwelling>(obj))
		{
			dwelling->tempOwner = PlayerColor::NEUTRAL;
			return;
		}
		if(obj->ID == Obj::MINE || obj->ID == Obj::ABANDONED_MINE || obj->ID == Obj::SHIPYARD)
			obj->tempOwner = PlayerColor::NEUTRAL; // 船坞没有主人时存档里会写成 invalid，读图报错
		if(!opt["json"].isNull())
		{
			// 其余物件（如隐士草庐的任务与奖励）按 VCMI 地图 JSON 的 options 格式反序列化
			JsonNode wrapped;
			wrapped["options"] = opt["json"];
			wrapped.setModScope(ModScope::scopeGame());
			JsonDeserializer handler(nullptr, wrapped);
			obj->serializeJson(handler); // 读取时只处理 options
		}
	}

	// 访问格的候选：原格优先，其次按距离由近到远（最多 shift 格），平移后的访问格不能在道路、障碍格上
	std::vector<int3> visitCandidates(const int3 & cell, int shift) const
	{
		std::vector<int3> out = {cell};
		std::vector<std::pair<int, int3>> more;
		for(int dy = -shift; dy <= shift; dy++)
			for(int dx = -shift; dx <= shift; dx++)
			{
				int3 p = cell + int3(dx, dy, 0);
				if((dx || dy) && tileFree(p) && !keepFree.count(p) && !roadCells.count(p) && !obstacleCells.count(p))
					more.emplace_back(dx * dx + dy * dy, p);
			}
		std::stable_sort(more.begin(), more.end(), [](const auto & a, const auto & b){ return a.first < b.first; });
		for(const auto & m : more)
			out.push_back(m.second);
		return out;
	}

	std::shared_ptr<CGObjectInstance> place(const JsonNode & entry)
	{
		int3 cell = cellOf(entry["cell"]);
		int baseShift = entry["shift"].isNull() ? 0 : static_cast<int>(entry["shift"].Integer());
		int retryShift = entry["shiftRetry"].isNull() ? baseShift : static_cast<int>(entry["shiftRetry"].Integer());
		// 轮次：正常平移 →（城镇）允许压道路 →（仍放不下）放宽平移半径
		std::vector<std::pair<int, bool>> passes = {{baseShift, false}};
		if(entry["allowRoad"].Bool())
			passes.emplace_back(baseShift, true);
		if(retryShift > baseShift)
			passes.emplace_back(retryShift, entry["allowRoad"].Bool());
		needWater = entry["needWater"].Bool() ? 1 : 0;
		everyRoot = entry["everyRoot"].Bool();
		spec_id = entry["id"].String();
		curZone = spec_id.substr(0, spec_id.find('-'));
		if(needWater)
		{
			// 船坞：先按严格规则把各轮试一遍，再按兜底规则试一遍
			auto copy = passes;
			for(const auto & pr : copy)
				passes.push_back(pr);
		}
		for(size_t pi = 0; pi < passes.size(); pi++)
		{
		const auto & [shift, roadOk] = passes[pi];
		if(needWater && pi * 2 >= passes.size())
			needWater = 2;
		allowRoad = roadOk;
		int candIndex = 0;
		for(const auto & cand : entry["candidates"].Vector())
		{
			auto handler = LIBRARY->objtypeh->getHandlerFor(ModScope::scopeMap(), cand["type"].String(), cand["subtype"].String());
			bool asBoat = cand["type"].String() == "boat";      // 渡口兜底：放不下船坞时只停一条船（必须在水面上）
			int need = needWater;
			if(asBoat && need == 1)
			{
				// 严格、兜底两种船坞规则都试完（后半轮）才退到只停船
				candIndex++;
				continue;
			}
			if(cand["type"].String() != "shipyard")
				needWater = 0;
			waterObject = asBoat;
			for(const auto & visit : visitCandidates(cell, shift))
			{
			if(asBoat && !map->getTile(visit).isWater())
				continue;
			auto terrain = map->getTile(visit).getTerrainID();
			auto templates = handler->getTemplates(terrain);
			if(templates.empty())
				templates = handler->getTemplates();
			for(const auto & tmpl : templates)
			{
				int3 anchor = tmpl->isVisitable() ? visit + tmpl->getVisitableOffset() : visit;
				std::vector<int3> access;
				// needVisit（两侧都要能进）只对关隘类（驻军）有效；兜底的野怪不要求
				bool gateLike = cand["type"].String().rfind("garrison", 0) == 0;
				if(!fits(*tmpl, anchor, visit, gateLike ? entry["needVisit"] : JsonNode(), &access))
					continue;
				std::vector<int3> own;
				for(int y = 0; y < static_cast<int>(tmpl->getHeight()); y++)
					for(int x = 0; x < static_cast<int>(tmpl->getWidth()); x++)
						if(tmpl->isBlockedAt(x, y))
							own.push_back(anchor - int3(x, y, 0));
				// 怪物不挡路；关隘只有访问格能过，其余占地按阻挡算
				std::vector<int3> extra;
				if(cand["type"].String() != "monster")
					for(const auto & p : own)
						if(!(cand["type"].String().rfind("garrison", 0) == 0 && p == visit))
							extra.push_back(p);
				// 地下通道：另一端已经放下时，先临时连上再查连通（否则地下一端永远“走不到”）
				std::optional<int3> partner;
				if(cand["type"].String() == "subterraneanGate" && gateVisit.count(entry["pairWith"].String()))
				{
					partner = gateVisit[entry["pairWith"].String()];
					links[idx(visit)] = idx(*partner);
					links[idx(*partner)] = idx(visit);
				}
				// 主城自己就是起点，不查连通（多块大陆时后放的主城走不到先放的）
				bool mainTown = entry["root"].Bool();     // 导出器标出的各家主城
				bool linked = mainTown || connected(extra, access);
				if(linked && needWater == 2)
				{
					// 兜底规则：出船格旁至少一格陆地不坐船也走得到
					std::set<int3> ownSet(own.begin(), own.end());
					auto bt = boatTileFor(visit, ownSet);
					bool any = false;
					if(bt)
						for(const auto & n : boardNear(*bt, ownSet))
							if(!any && connected(extra, {n}, false))
								any = true;
					linked = any;
				}
				if(partner && !linked)
				{
					links.erase(idx(visit));
					links.erase(idx(*partner));
				}
				if(!linked)
					continue;
				auto obj = handler->create(map->cb, tmpl);
				obj->setAnchorPos(anchor);
				configure(obj, cand);
				map->getEditManager()->insertObject(obj);
				walkBase.clear(); // 下次检查时重算可走位图
				if(needWater)
					placeBoat(entry, visit);
				if(asBoat)
				{
					boatTiles.insert(visit);
					walkBase.clear();
				}
				if(cand["type"].String() == "subterraneanGate")
					linkGate(entry, visit);
				reservedVisit.insert(visit);
				placedById[entry["id"].String()] = obj;
				accessById[entry["id"].String()] = access;
				for(const auto & a : access)
				{
					keepFree.insert(a);
					requiredAccess.push_back(a);
					requiredZone.push_back(curZone);
				}
				if(mainTown && !access.empty())
				{
					roots.push_back(access.front());
					rootZone.push_back(curZone);
					std::vector<int3> around;      // 英雄站在主城格上，可以走到它周围任一可走格（访问格可能是被乱石围住的死角）
					for(int dy = -1; dy <= 1; dy++)
						for(int dx = -1; dx <= 1; dx++)
							if((dx || dy) && inMap(visit + int3(dx, dy, 0)))
								around.push_back(visit + int3(dx, dy, 0));
					rootAccess.push_back(around);
					walkBase.clear();
				}
				rootReachStale = true;
				JsonNode r;
				r["id"].String() = entry["id"].String();
				r["type"].String() = cand["type"].String();
				r["subtype"].String() = cand["subtype"].String();
				r["candidate"].Integer() = candIndex;
				r["template"].String() = tmpl->animationFile.getOriginalName();
				r["instance"].String() = obj->instanceName;
				r["anchor"].Vector() = {JsonNode(anchor.x), JsonNode(anchor.y)};
				r["visit"].Vector() = {JsonNode(visit.x), JsonNode(visit.y)};
				r["shifted"].Bool() = visit != cell;
				r["shiftDistance"].Integer() = std::max(std::abs(visit.x - cell.x), std::abs(visit.y - cell.y));
				r["overRoad"].Bool() = allowRoad;
				if(visit.z)
					r["level"].Integer() = visit.z;
				report["placed"].Vector().push_back(r);
				allowRoad = false;
				needWater = false;
				waterObject = false;
				return obj;
			}
			}
			needWater = need;
			waterObject = false;
			candIndex++;
		}
		}
		allowRoad = false;
		needWater = false;
		warn("no fitting template for " + entry["id"].String());
		JsonNode r;
		r["id"].String() = entry["id"].String();
		report["failed"].Vector().push_back(r);
		return nullptr;
	}

	// 船坞的出船格上放一条船（mapgen 设定：每个渡口停 1 条渡船）
	void placeBoat(const JsonNode & entry, const int3 & visit)
	{
		auto tile = boatTileFor(visit);
		if(!tile)
		{
			warn("no water for boat of " + entry["id"].String());
			return;
		}
		std::string sub = entry["boat"].isNull() ? "boatCastle" : entry["boat"].String();
		auto handler = LIBRARY->objtypeh->getHandlerFor(ModScope::scopeMap(), "boat", sub);
		auto templates = handler->getTemplates(map->getTile(*tile).getTerrainID());
		if(templates.empty())
			templates = handler->getTemplates();
		auto tmpl = templates.front();
		auto boat = handler->create(map->cb, tmpl);
		boat->setAnchorPos(*tile + tmpl->getVisitableOffset());
		map->getEditManager()->insertObject(boat);
		boatTiles.insert(*tile);
		walkBase.clear();
		// 登船格留空（后放的物件、守军不能压），并要求一直能从主城走到
		// 只登记不坐船就走得到的登船格；登记了走不到的格会让后面所有物件的连通检查都失败
		std::optional<int3> n = boardFrom(visit, *tile);
		if(n && !connected({}, {*n}, false))
			n.reset();
		if(!n)
			for(const auto & c : boardNear(*tile))
				if(!n && connected({}, {c}, false))
					n = c;
		if(n)
		{
			keepFree.insert(*n);
			requiredAccess.push_back(*n);
			requiredZone.push_back("boat");     // 登船格不算进“本出生区”核对（登记时只要求从任一主城走得到）
		}
		else
			warn("no reachable boarding tile for " + entry["id"].String());
		JsonNode r;
		r["id"].String() = entry["id"].String() + "#boat";
		r["tile"].Vector() = {JsonNode(tile->x), JsonNode(tile->y)};
		report["boats"].Vector().push_back(r);
	}

	// 地下通道：两端都放下后登记为瞬移连接（引擎开局时按“最近的另一层通道”配对，check 模式会核对）
	void linkGate(const JsonNode & entry, const int3 & visit)
	{
		gateVisit[entry["id"].String()] = visit;
		auto it = gateVisit.find(entry["pairWith"].String());
		if(it == gateVisit.end())
			return;
		links[idx(visit)] = idx(it->second);
		links[idx(it->second)] = idx(visit);
		walkBase.clear();
	}

	void placeGuard(const JsonNode & entry, const JsonNode & guard, const int3 & visit)
	{
		// 守军放在访问邻格旁边（守护区盖住访问邻格，必须先打），其次放在物件访问格旁边
		std::vector<int3> access = accessById[entry["id"].String()];
		std::vector<int3> near;
		for(const auto & a : access)
			for(const auto & c : guard["near"].Vector())
				if(std::abs(cellOf(c).x - a.x) <= 1 && std::abs(cellOf(c).y - a.y) <= 1)
					near.push_back(cellOf(c));
		for(const auto & a : access)
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
					if(dx || dy)
						near.push_back(a + int3(dx, dy, 0));
		for(const auto & c : guard["near"].Vector())
			near.push_back(cellOf(c));
		for(const auto & p : near)
		{
			if(std::abs(p.x - visit.x) > 2 || std::abs(p.y - visit.y) > 2 || p == visit)
				continue;
			if(keepFree.count(p))
				continue;
			if(!tileFree(p) || obstacleCells.count(p) || reservedVisit.count(p))
				continue;
			JsonNode g;
			g["id"].String() = entry["id"].String() + "#guard";
			g["cell"].Vector().resize(3);
			g["cell"].Vector()[0].Integer() = p.x;
			g["cell"].Vector()[1].Integer() = p.y;
			g["cell"].Vector()[2].Integer() = p.z;
			JsonNode cand;
			cand["type"].String() = "monster";
			cand["subtype"].String() = guard["creature"].String();
			cand["options"]["power"].Float() = guard["power"].Float();
			if(!guard["count"].isNull())
				cand["options"]["count"].Integer() = guard["count"].Integer();
			g["candidates"].Vector().push_back(cand);
			if(place(g))
				return;
			report["failed"].Vector().pop_back();
			warnings--;
			report["warnings"].Vector().pop_back();
		}
		warn("no tile for guard of " + entry["id"].String());
	}

	void placeObjects()
	{
		for(const auto & entry : spec["objects"].Vector())
		{
			auto obj = place(entry);
			if(obj && !entry["guard"].isNull())
				placeGuard(entry, entry["guard"], obj->visitablePos());
		}
	}

	void setupPlayers()
	{
		for(const auto & p : spec["players"].Vector())
		{
			auto c = color(p["color"]);
			auto & info = map->players.at(c.getNum());
			info.canHumanPlay = true;
			info.canComputerPlay = true;
			info.allowedFactions = {FactionID(requireId("faction", p["faction"].String()))};
			info.isFactionRandom = false;
			auto it = placedById.find(p["townId"].String());
			if(it != placedById.end())
			{
				info.hasMainTown = true;
				info.generateHeroAtMainTown = true;
				info.posOfMainTown = it->second->anchorPos();
			}
			if(!info.hasMainTown)
				warn("player " + p["color"].String() + " has no main town");
		}
	}

	// 障碍物：与引擎 collectPossibleObstacles 同样的筛选（静态物件、能放在该地形），
	// 但要求每个阻挡格都落在待填的不可通行格里（编辑器的填充允许溢出，会压到道路）。
	// 大的先放，同尺寸随机；剩下盖不住的格改成岩石地形。
	void placeObstacles()
	{
		auto * edit = map->getEditManager();
		std::set<int3> todo;
		for(const auto & p : obstacleCells)
			if(tileFree(p))
				todo.insert(p);
		std::map<TerrainId, std::vector<std::pair<std::shared_ptr<AObjectTypeHandler>, std::shared_ptr<const ObjectTemplate>>>> byTerrain;
		auto collect = [&](TerrainId terrain)
		{
			auto & list = byTerrain[terrain];
			if(!list.empty())
				return;
			for(auto primaryID : LIBRARY->objtypeh->knownObjects())
				for(auto secondaryID : LIBRARY->objtypeh->knownSubObjects(primaryID))
				{
					auto handler = LIBRARY->objtypeh->getHandlerFor(primaryID, secondaryID);
					if(!handler->isStaticObject())
						continue;
					for(const auto & temp : handler->getTemplates())
						if(temp->canBePlacedAt(terrain) && temp->getBlockMapOffset().isValid() && !temp->getBlockedOffsets().empty())
							list.emplace_back(handler, temp);
				}
			std::stable_sort(list.begin(), list.end(), [](const auto & a, const auto & b)
				{ return a.second->getBlockedOffsets().size() > b.second->getBlockedOffsets().size(); });
		};
		int placed = 0;
		// 从右下往左上扫（障碍物锚点在右下角）
		std::vector<int3> order(todo.rbegin(), todo.rend());
		std::sort(order.begin(), order.end(), [](const int3 & a, const int3 & b){ return a.y != b.y ? a.y > b.y : a.x > b.x; });
		for(const auto & tile : order)
		{
			if(!todo.count(tile))
				continue;
			auto terrain = map->getTile(tile).getTerrainID();
			collect(terrain);
			auto list = byTerrain[terrain];
			// 同尺寸内打乱，尺寸从大到小
			for(size_t i = 0; i < list.size();)
			{
				size_t j = i;
				while(j < list.size() && list[j].second->getBlockedOffsets().size() == list[i].second->getBlockedOffsets().size())
					j++;
				for(size_t k = j; k > i + 1; k--)
					std::swap(list[k - 1], list[i + rng.nextInt(0, static_cast<int>(k - i - 1))]);
				i = j;
			}
			bool done = false;
			for(const auto & [handler, temp] : list)
			{
				// getBlockedOffsets 是负偏移：阻挡格 = 锚点 + 偏移
				for(const auto & off : temp->getBlockedOffsets())
				{
					int3 anchor = tile - off;
					bool ok = inMap(anchor);
					for(const auto & o2 : temp->getBlockedOffsets())
					{
						int3 q = anchor + o2;
						if(!todo.count(q))
						{
							ok = false;
							break;
						}
					}
					if(!ok)
						continue;
					auto obj = handler->create(map->cb, temp);
					obj->setAnchorPos(anchor);
					edit->insertObject(obj);
					for(const auto & o2 : temp->getBlockedOffsets())
						todo.erase(anchor + o2);
					placed++;
					done = true;
					break;
				}
				if(done)
					break;
			}
		}
		int uncovered = static_cast<int>(todo.size());
		if(!todo.empty())
		{
			edit->getTerrainSelection().clearSelection();
			for(const auto & p : todo)
				edit->getTerrainSelection().select(p);
			edit->drawTerrain(TerrainId(requireId("terrain", "rock")), 0, &rng);
			edit->getTerrainSelection().clearSelection();
		}
		report["obstacles"].Integer() = placed;
		report["obstacleCells"].Integer() = static_cast<int>(obstacleCells.size());
		report["uncoveredRock"].Integer() = uncovered;
	}

	void build(const std::string & out)
	{
		createMap();
		paintTerrain();
		placeObjects();
		setupPlayers();
		placeObstacles();
		map->calculateGuardingGreaturePositions();
		CMapService().saveMap(map, boost::filesystem::path(out));
		report["objects"].Integer() = static_cast<int>(map->getObjects().size());
		report["warningCount"].Integer() = warnings;
	}
};

// 读回检查：对象、玩家、主城出发（无视守军和禁制）能走到的物件
JsonNode checkMap(const std::string & path, const std::string & probePath = "")
{
	std::ifstream stream(path, std::ios::binary);
	if(!stream)
		throw std::runtime_error("Cannot open " + path);
	std::vector<uint8_t> data((std::istreambuf_iterator<char>(stream)), {});
	auto map = CMapService().loadMap(data.data(), static_cast<int>(data.size()), boost::filesystem::path(path).stem().string(), "", "UTF-8", nullptr);
	JsonNode out;
	out["width"].Integer() = map->width;
	out["height"].Integer() = map->height;
	out["levels"].Integer() = map->levels();
	std::map<std::string, int> counts;
	for(const auto & obj : map->getObjects())
		counts[obj->getTypeName() + "/" + obj->getSubtypeName()]++;
	for(const auto & [k, v] : counts)
		out["objectsByType"][k].Integer() = v;
	out["objects"].Integer() = static_cast<int>(map->getObjects().size());

	auto passableObstacle = [&](const TerrainTile & t, const int3 & pos)
	{
		// 无视守军：怪物、关隘、禁制（结界守卫）所在格视为可通行
		for(const auto & id : t.blockingObjects)
		{
			auto o = map->getObject(id);
			bool gate = o->ID == Obj::GARRISON || o->ID == Obj::GARRISON2 || o->ID == Obj::BORDERGUARD || o->ID == Obj::BORDER_GATE
				|| o->ID == Obj::SUBTERRANEAN_GATE;
			if(o->ID != Obj::MONSTER && !(gate && o->visitablePos() == pos))
				return false;
		}
		return t.entrableTerrain();
	};
	// 船、船坞出船格、地下通道配对与玩家无关，只算一次
	Walker wk;
	wk.w = map->width;
	wk.h = map->height;
	wk.levels = map->levels();
	auto land = [&](int i){ int3 p = wk.pos(i); const auto & t = map->getTile(p); return !t.isWater() && passableObstacle(t, p); };
	auto water = [&](int i){ const auto & t = map->getTile(wk.pos(i)); return t.isWater() && (!t.blocked() || t.visitable()); };
	std::set<int> boats;
	for(const auto & obj : map->getObjects())
	{
		if(obj->ID == Obj::BOAT)
			boats.insert(wk.idx(obj->visitablePos()));
		if(obj->ID == Obj::SHIPYARD)
			for(const auto & off : SHIPYARD_OUT)
			{
				int3 t = obj->visitablePos() + off;
				const auto & tt = map->isInTheMap(t) ? map->getTile(t) : map->getTile(obj->visitablePos());
				bool boatHere = false;
				if(map->isInTheMap(t))
					for(const auto & id : tt.visitableObjects)
						if(map->getObject(id)->ID == Obj::BOAT)
							boatHere = true;
				// 与引擎 bestLocation 相同：空水面，或已经停着船的水面
				if(map->isInTheMap(t) && tt.isWater() && !tt.blocked() && (!tt.visitable() || boatHere))
				{
					boats.insert(wk.idx(t));
					break;
				}
			}
	}
	std::map<int, int> links;
	{
		std::vector<const CGObjectInstance *> gates;
		for(const auto & obj : map->getObjects())
			if(obj->ID == Obj::SUBTERRANEAN_GATE && obj->isVisitable())
				gates.push_back(obj);
		std::sort(gates.begin(), gates.end(), [](auto * a, auto * b){ return a->visitablePos() < b->visitablePos(); });
		std::set<const CGObjectInstance *> used;
		for(auto * a : gates)
		{
			if(used.count(a))
				continue;
			const CGObjectInstance * best = nullptr;
			si32 bd = std::numeric_limits<si32>::max();
			for(auto * b : gates)
			{
				if(a == b || used.count(b) || b->visitablePos().z <= a->visitablePos().z)
					continue;
				si32 d = b->visitablePos().dist2dSQ(a->visitablePos());
				if(d < bd)
				{
					bd = d;
					best = b;
				}
			}
			used.insert(a);
			if(best)
			{
				used.insert(best);
				links[wk.idx(a->visitablePos())] = wk.idx(best->visitablePos());
				links[wk.idx(best->visitablePos())] = wk.idx(a->visitablePos());
				JsonNode pr;
				pr.Vector() = {JsonNode(a->visitablePos().toString()), JsonNode(best->visitablePos().toString())};
				out["gatePairs"].Vector().push_back(pr);
			}
		}
	}
	// 水域（第十轮）：按船能走的水面（可行船、没被物件挡住；船所在格算水面）8 邻划片，引擎地形校正改坏海峡时这里会多出片数
	{
		std::vector<int> sea(wk.size(), -1);
		int nsea = 0;
		for(int i = 0; i < wk.size(); i++)
		{
			if(sea[i] >= 0 || !water(i))
				continue;
			std::vector<int> q = {i};
			sea[i] = nsea;
			for(size_t h = 0; h < q.size(); h++)
			{
				int3 c = wk.pos(q[h]);
				for(int dy = -1; dy <= 1; dy++)
					for(int dx = -1; dx <= 1; dx++)
					{
						int3 n = c + int3(dx, dy, 0);
						if((dx || dy) && map->isInTheMap(n) && sea[wk.idx(n)] < 0 && water(wk.idx(n)))
						{
							sea[wk.idx(n)] = nsea;
							q.push_back(wk.idx(n));
						}
					}
			}
			out["seaSizes"].Vector().emplace_back(static_cast<si64>(q.size()));
			nsea++;
		}
		for(int b : boats)
		{
			JsonNode node;
			int3 p = wk.pos(b);
			node["pos"].Vector() = {JsonNode(p.x), JsonNode(p.y), JsonNode(p.z)};
			node["sea"].Integer() = sea[b];
			out["boatSeas"].Vector().push_back(node);
		}
		// 探测格：调用方给的格（河道、浅滩、港口岸边等）读回后的状态
		if(!probePath.empty())
		{
			JsonNode probes = readJsonFile(probePath);
			for(const auto & c : probes.Vector())
			{
				int3 p(c.Vector()[0].Integer(), c.Vector()[1].Integer(), c.Vector().size() > 2 ? c.Vector()[2].Integer() : 0);
				JsonNode node;
				node["pos"] = c;
				if(map->isInTheMap(p))
				{
					const auto & t = map->getTile(p);
					node["water"].Bool() = t.isWater();
					node["blocked"].Bool() = t.blocked();
					node["visitable"].Bool() = t.visitable();
					node["walkable"].Bool() = land(wk.idx(p));
					node["terrain"].String() = t.getTerrain()->getJsonKey();
					node["river"].Bool() = t.hasRiver();
					std::set<int> adj;
					for(int dy = -1; dy <= 1; dy++)
						for(int dx = -1; dx <= 1; dx++)
						{
							int3 n = p + int3(dx, dy, 0);
							if((dx || dy) && map->isInTheMap(n) && sea[wk.idx(n)] >= 0)
								adj.insert(sea[wk.idx(n)]);
						}
					for(int a : adj)
						node["seas"].Vector().emplace_back(static_cast<si64>(a));
				}
				out["probes"].Vector().push_back(node);
			}
		}
	}
	for(int c = 0; c < PlayerColor::PLAYER_LIMIT_I; c++)
	{
		const auto & info = map->players[c];
		if(!info.canAnyonePlay())
			continue;
		JsonNode p;
		p["color"].String() = PlayerColor(c).toString();
		p["hasMainTown"].Bool() = info.hasMainTown;
		p["generateHero"].Bool() = info.generateHeroAtMainTown;
		p["faction"].String() = info.allowedFactions.empty() ? "" : (*info.allowedFactions.begin()).toEntity(LIBRARY)->getJsonKey();
		// BFS：步行 + 坐船（船所在格、船坞出船格可登船）+ 地下通道（按引擎开局时的配对规则：每个地表通道配最近的地下通道）
		int3 start(-1, -1, -1);
		for(const auto & obj : map->getObjects<CGTownInstance>())
			if(obj->anchorPos() == info.posOfMainTown)
				start = obj->visitablePos();
		std::vector<int> mark(wk.size(), 0);
		std::vector<int> q;
		if(start.isValid())
		{
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
				{
					int3 n = start + int3(dx, dy, 0);
					if(map->isInTheMap(n) && land(wk.idx(n)) && !mark[wk.idx(n)])
					{
						mark[wk.idx(n)] = 1;
						q.push_back(wk.idx(n));
					}
				}
		}
		wk.run(mark, 1, q, land, water, [&](int i){ return boats.count(i) > 0; }, links);
		auto seenAt = [&](const int3 & p){ return map->isInTheMap(p) && mark[wk.idx(p)] == 1; };
		int visitable = 0, reached = 0;
		JsonNode missing;
		for(const auto & obj : map->getObjects())
		{
			if(!obj->isVisitable() || obj->ID == Obj::HERO)
				continue;
			visitable++;
			int3 v = obj->visitablePos();
			bool ok = seenAt(v);
			for(int dy = -1; dy <= 1 && !ok; dy++)
				for(int dx = -1; dx <= 1 && !ok; dx++)
				{
					int3 n = v + int3(dx, dy, 0);
					if((dx || dy) && seenAt(n) && obj->appearance->isVisitableFrom(n.x - v.x, n.y - v.y))
						ok = true;
				}
			if(ok)
				reached++;
			else if(missing.Vector().size() < 20)
				missing.Vector().emplace_back(obj->instanceName + "@" + v.toString());
		}
		p["visitableObjects"].Integer() = visitable;
		p["reachable"].Integer() = reached;
		p["unreachable"] = missing;
		out["players"].Vector().push_back(p);
	}
	return out;
}
}

void writeReport(const std::string & path, const JsonNode & report)
{
	std::ofstream out(path, std::ios::binary);
	out << report.toCompactString();
	if(!out)
		throw std::runtime_error("Cannot write " + path);
}

int main(int argc, char ** argv)
{
	try
	{
		if(argc < 4)
		{
			std::cerr << "Usage: vmap_tool build SPEC.json OUT.vmap LOG.txt | vmap_tool check MAP.vmap LOG.txt [mod ...]\n";
			return 2;
		}
		std::string mode = argv[1];
		if(mode == "build" && argc < 5)
			throw std::runtime_error("build needs SPEC OUT LOG");
		CConsoleHandler console;
		CBasicLogConfigurator logConfig(boost::filesystem::path(argv[mode == "build" ? 4 : 3]), &console);
		logConfig.configureDefault();
		GameLibrary library;
		LIBRARY = &library;
		if(mode == "build")
		{
			if(argc < 5)
				throw std::runtime_error("build needs SPEC OUT LOG");
			auto spec = readJsonFile(argv[2]);
			std::vector<std::string> mods;
			for(const auto & m : spec["mods"].Vector())
				mods.push_back(m.String());
			library.initializeFilesystem(false, false, mods);
			library.initializeLibrary();
			spec.setModScope(ModScope::scopeGame());
			Builder builder(spec);
			builder.build(argv[3]);
			writeReport(std::string(argv[4]) + ".report.json", builder.report);
		}
		else if(mode == "check")
		{
			std::vector<std::string> mods = {"vcmi"};
			std::string probes;
			for(int i = 4; i < argc; i++)
			{
				std::string a = argv[i];
				if(a.rfind("--probes=", 0) == 0)
					probes = a.substr(9);
				else
					mods.emplace_back(a);
			}
			library.initializeFilesystem(false, false, mods);
			library.initializeLibrary();
			writeReport(std::string(argv[3]) + ".report.json", checkMap(argv[2], probes));
		}
		else
			throw std::runtime_error("Unknown mode " + mode);
		logConfig.deconfigure();
		return 0;
	}
	catch(const std::exception & e)
	{
		std::cerr << "vmap_tool failed: " << e.what() << '\n';
		return 1;
	}
}
