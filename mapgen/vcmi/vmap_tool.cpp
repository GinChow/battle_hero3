// 2026-11-21 · Claude：mapgen → VCMI .vmap 的引擎侧小工具（不改引擎，链接 build-sdl3 的 libvcmi）。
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
	return int3(static_cast<int>(node.Vector().at(0).Integer()), static_cast<int>(node.Vector().at(1).Integer()), 0);
}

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
	std::optional<int3> root;         // 连通检查的起点：第一座城的访问邻格

	// 连通检查：walkBase 为当前可走格位图（放下物件后整图重算一次），候选物件只在位图上临时盖掉自己的阻挡格
	std::vector<char> walkBase;
	std::vector<int> bfsMark;
	int bfsStamp = 0;

	int idx(const int3 & p) const { return p.y * map->width + p.x; }

	void rebuildWalk()
	{
		walkBase.assign(map->width * map->height, 0);
		for(int y = 0; y < map->height; y++)
			for(int x = 0; x < map->width; x++)
			{
				int3 p(x, y, 0);
				if(obstacleCells.count(p))
					continue;
				const auto & t = map->getTile(p);
				if(!t.entrableTerrain())
					continue;
				bool ok = true;
				for(const auto & id : t.blockingObjects)
				{
					auto o = map->getObject(id);
					// 怪物整格可“打过去”；关隘只有访问格能通过，墙格不行
					bool through = o->ID == Obj::MONSTER
						|| ((o->ID == Obj::GARRISON || o->ID == Obj::GARRISON2) && o->visitablePos() == p);
					if(!through)
						ok = false;
				}
				walkBase[idx(p)] = ok;
			}
	}

	// 从 root 出发（不走 extra），能否走到所有 requiredAccess 和 newAccess
	bool connected(const std::vector<int3> & extra, const std::vector<int3> & newAccess)
	{
		if(!root)
			return true;
		if(walkBase.empty())
			rebuildWalk();
		int n = map->width * map->height;
		if(static_cast<int>(bfsMark.size()) != n)
			bfsMark.assign(n, 0);
		std::vector<char> walk = walkBase;
		for(const auto & p : extra)
			if(inMap(p))
				walk[idx(p)] = 0;
		int r = idx(*root);
		if(!walk[r])
			return false;
		bfsStamp++;
		std::vector<int> q;
		q.reserve(n);
		q.push_back(r);
		bfsMark[r] = bfsStamp;
		for(size_t h = 0; h < q.size(); h++)
		{
			int cur = q[h];
			int cx = cur % map->width, cy = cur / map->width;
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
				{
					int nx = cx + dx, ny = cy + dy;
					if((!dx && !dy) || nx < 0 || ny < 0 || nx >= map->width || ny >= map->height)
						continue;
					int ni = ny * map->width + nx;
					if(walk[ni] && bfsMark[ni] != bfsStamp)
					{
						bfsMark[ni] = bfsStamp;
						q.push_back(ni);
					}
				}
		}
		auto reached = [&](const int3 & p) { return inMap(p) && bfsMark[idx(p)] == bfsStamp; };
		for(const auto & p : requiredAccess)
			if(!reached(p))
				return false;
		for(const auto & p : newAccess)
			if(!reached(p))
				return false;
		return true;
	}

	explicit Builder(JsonNode s) : spec(std::move(s)), rng(static_cast<int>(spec["seed"].Integer())) {}

	bool inMap(const int3 & p) const { return map->isInTheMap(p); }

	bool tileFree(const int3 & p) const
	{
		if(!inMap(p))
			return false;
		const auto & t = map->getTile(p);
		return t.entrableTerrain() && !t.blocked() && !t.visitable();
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
				if(!inMap(p) || !tileFree(p))
					return false;
				if(p != visit && (keepFree.count(p) || reservedVisit.count(p) || (!allowRoad && roadCells.count(p))))
					return false;
				own.insert(p);
			}
		if(!tmpl.isVisitable())
			return true;
		auto canVisitFrom = [&](const int3 & n)
		{
			if(!inMap(n) || own.count(n) || obstacleCells.count(n) || !tileFree(n))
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
		if(obj->ID == Obj::MINE || obj->ID == Obj::ABANDONED_MINE)
			obj->tempOwner = PlayerColor::NEUTRAL;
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
		for(const auto & [shift, roadOk] : passes)
		{
		allowRoad = roadOk;
		int candIndex = 0;
		for(const auto & cand : entry["candidates"].Vector())
		{
			auto handler = LIBRARY->objtypeh->getHandlerFor(ModScope::scopeMap(), cand["type"].String(), cand["subtype"].String());
			for(const auto & visit : visitCandidates(cell, shift))
			{
			auto terrain = map->getTile(visit).getTerrainID();
			auto templates = handler->getTemplates(terrain);
			if(templates.empty())
				templates = handler->getTemplates();
			for(const auto & tmpl : templates)
			{
				int3 anchor = tmpl->isVisitable() ? visit + tmpl->getVisitableOffset() : visit;
				std::vector<int3> access;
				if(!fits(*tmpl, anchor, visit, entry["needVisit"], &access))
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
				if(!connected(extra, access))
					continue;
				auto obj = handler->create(map->cb, tmpl);
				obj->setAnchorPos(anchor);
				configure(obj, cand);
				map->getEditManager()->insertObject(obj);
				walkBase.clear(); // 下次检查时重算可走位图
				reservedVisit.insert(visit);
				placedById[entry["id"].String()] = obj;
				accessById[entry["id"].String()] = access;
				for(const auto & a : access)
				{
					keepFree.insert(a);
					requiredAccess.push_back(a);
					if(!root)
						root = a;
				}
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
				report["placed"].Vector().push_back(r);
				allowRoad = false;
				return obj;
			}
			}
			candIndex++;
		}
		}
		allowRoad = false;
		warn("no fitting template for " + entry["id"].String());
		JsonNode r;
		r["id"].String() = entry["id"].String();
		report["failed"].Vector().push_back(r);
		return nullptr;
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
			g["cell"].Vector().resize(2);
			g["cell"].Vector()[0].Integer() = p.x;
			g["cell"].Vector()[1].Integer() = p.y;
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
JsonNode checkMap(const std::string & path)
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
			bool gate = o->ID == Obj::GARRISON || o->ID == Obj::GARRISON2 || o->ID == Obj::BORDERGUARD || o->ID == Obj::BORDER_GATE;
			if(o->ID != Obj::MONSTER && !(gate && o->visitablePos() == pos))
				return false;
		}
		return t.entrableTerrain();
	};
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
		// BFS
		int3 start(-1, -1, -1);
		for(const auto & obj : map->getObjects<CGTownInstance>())
			if(obj->anchorPos() == info.posOfMainTown)
				start = obj->visitablePos();
		std::set<int3> seen;
		std::deque<int3> q;
		if(start.isValid())
		{
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
				{
					int3 n = start + int3(dx, dy, 0);
					if(map->isInTheMap(n) && passableObstacle(map->getTile(n), n) && !seen.count(n))
					{
						seen.insert(n);
						q.push_back(n);
					}
				}
		}
		while(!q.empty())
		{
			int3 cur = q.front();
			q.pop_front();
			for(int dy = -1; dy <= 1; dy++)
				for(int dx = -1; dx <= 1; dx++)
				{
					int3 n = cur + int3(dx, dy, 0);
					if((dx || dy) && map->isInTheMap(n) && !seen.count(n) && passableObstacle(map->getTile(n), n))
					{
						seen.insert(n);
						q.push_back(n);
					}
				}
		}
		int visitable = 0, reached = 0;
		JsonNode missing;
		for(const auto & obj : map->getObjects())
		{
			if(!obj->isVisitable() || obj->ID == Obj::HERO)
				continue;
			visitable++;
			int3 v = obj->visitablePos();
			bool ok = seen.count(v) > 0;
			for(int dy = -1; dy <= 1 && !ok; dy++)
				for(int dx = -1; dx <= 1 && !ok; dx++)
				{
					int3 n = v + int3(dx, dy, 0);
					if((dx || dy) && seen.count(n) && obj->appearance->isVisitableFrom(n.x - v.x, n.y - v.y))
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
			for(int i = 4; i < argc; i++)
				mods.emplace_back(argv[i]);
			library.initializeFilesystem(false, false, mods);
			library.initializeLibrary();
			writeReport(std::string(argv[3]) + ".report.json", checkMap(argv[2]));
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
