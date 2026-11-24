// 2026-11-24 · Claude：探路实验① 的引擎侧小工具（不改引擎，链接 build-sdl3 的 libvcmi）。
//
//   ai30_tool gen   TEMPLATE SIZE SEED PLAYERS OUT.vmap LOG.txt   用引擎自带随机图生成器（CMapGenerator）按原版模板生成地上一层随机图
//   ai30_tool stats SAVE.vsgm1 LOG.txt                             读自动存档，输出各家拥有的城镇、建筑、矿、英雄、资源（JSON）
//   ai30_tool list  LOG.txt                                        列出所有随机图模板及其玩家数、尺寸范围
//
// 必须在含 config/、Mods/ 的目录（build-sdl3/bin）里运行，原版数据由 HOME 下的 vcmi 目录提供。只加载 vcmi 模组（原版内容）。
#include "Global.h"
#include "lib/TerrainHandler.h"
#include "lib/GameLibrary.h"
#include "lib/CConsoleHandler.h"
#include "lib/CPlayerState.h"
#include "lib/callback/EditorCallback.h"
#include "lib/gameState/CGameState.h"
#include "lib/json/JsonNode.h"
#include "lib/logging/CBasicLogConfigurator.h"
#include "lib/mapping/CMap.h"
#include "lib/mapping/CMapService.h"
#include "lib/mapObjects/CGHeroInstance.h"
#include "lib/mapObjects/CGTownInstance.h"
#include "lib/mapObjects/MiscObjects.h"
#include "lib/rmg/CMapGenerator.h"
#include "lib/rmg/CMapGenOptions.h"
#include "lib/rmg/CRmgTemplate.h"
#include "lib/rmg/CRmgTemplateStorage.h"
#include "lib/serializer/CLoadFile.h"
#include "lib/entities/ResourceTypeHandler.h"
#include "lib/texts/CGeneralTextHandler.h"
#include <fstream>
#include <iostream>

namespace
{
void writeReport(const std::string & path, const JsonNode & report)
{
	std::ofstream out(path, std::ios::binary);
	out << report.toString();
	if(!out)
		throw std::runtime_error("Cannot write " + path);
}

JsonNode listTemplates()
{
	JsonNode out;
	for(const auto * tpl : LIBRARY->tplh->getTemplates())
	{
		JsonNode t;
		t["name"].String() = tpl->getName();
		t["id"].String() = tpl->getId();
		auto range = tpl->getPlayers();
		t["minPlayers"].Integer() = range.minValue();
		t["maxPlayers"].Integer() = range.maxValue();
		auto sizes = tpl->getMapSizes();
		t["minSize"].String() = std::to_string(sizes.first.x) + "x" + std::to_string(sizes.first.y) + "x" + std::to_string(sizes.first.z);
		t["maxSize"].String() = std::to_string(sizes.second.x) + "x" + std::to_string(sizes.second.y) + "x" + std::to_string(sizes.second.z);
		out.Vector().push_back(t);
	}
	return out;
}

JsonNode generate(const std::string & templateName, int size, int seed, int players, const std::string & out)
{
	EditorCallback cb(nullptr);
	CMapGenOptions opts;
	opts.setWidth(size);
	opts.setHeight(size);
	opts.setLevels(1);
	opts.setHumanOrCpuPlayerCount(players);
	opts.setCompOnlyPlayerCount(0);
	opts.setMapTemplate(templateName);
	if(!opts.getMapTemplate())
		throw std::runtime_error("template not found: " + templateName);
	if(!opts.checkOptions())
		throw std::runtime_error("options do not fit template " + templateName);

	CMapGenerator generator(opts, &cb, seed);
	auto map = generator.generate();
	cb.setMap(map.get()); // 存图时物件序列化要经回调读地图
	CMapService().saveMap(map, boost::filesystem::path(out));

	JsonNode report;
	report["template"].String() = templateName;
	report["size"].Integer() = size;
	report["levels"].Integer() = 1;
	report["seed"].Integer() = seed;
	report["players"].Integer() = players;
	report["objects"].Integer() = static_cast<int>(map->getObjects().size());
	report["mapName"].String() = map->name.toString(LIBRARY->generaltexth.get());
	int towns = 0, mines = 0;
	for(const auto * obj : map->getObjects())
	{
		if(dynamic_cast<const CGTownInstance *>(obj))
			towns++;
		if(dynamic_cast<const CGMine *>(obj))
			mines++;
	}
	report["towns"].Integer() = towns;
	report["mines"].Integer() = mines;
	return report;
}

JsonNode stats(const std::string & path)
{
	CLoadFile lf(path, nullptr);
	auto gs = std::make_shared<CGameState>();
	gs->loadGame(lf);
	gs->preInit(LIBRARY);

	JsonNode report;
	report["day"].Integer() = gs->day;
	auto & map = gs->getMap();

	std::map<PlayerColor, JsonNode> perPlayer;
	for(const auto & [color, state] : gs->players)
	{
		if(!color.isValidPlayer())
			continue;
		JsonNode & p = perPlayer[color];
		p["color"].String() = color.toString();
		p["status"].Integer() = static_cast<int>(state.status);
		p["heroes"].Integer() = static_cast<int>(state.getHeroes().size());
		p["towns"].Integer() = static_cast<int>(state.getTowns().size());
		int buildings = 0;
		for(const auto * town : state.getTowns())
		{
			JsonNode t;
			t["id"].Integer() = town->id.getNum();
			t["faction"].String() = town->getFactionID().toEntity(LIBRARY)->getJsonKey();
			t["buildings"].Integer() = static_cast<int>(town->getBuildings().size());
			buildings += static_cast<int>(town->getBuildings().size());
			p["townList"].Vector().push_back(t);
		}
		p["townBuildings"].Integer() = buildings;
		p["mines"].Integer() = 0;
		JsonNode heroLevels;
		for(const auto * hero : state.getHeroes())
		{
			heroLevels.Vector().emplace_back(static_cast<int64_t>(hero->level));
			// 2026-11-24 探路④：英雄坐标、当前行动力、陆地满额行动力（含技能、宝物等加成）
			JsonNode h;
			h["name"].String() = hero->getNameTextID();
			h["pos"].String() = hero->anchorPos().toString();
			h["movement"].Integer() = hero->movementPointsRemaining();
			h["maxLand"].Integer() = hero->movementPointsLimit();
			h["terrain"].String() = map.getTile(hero->visitablePos()).getTerrain()->getJsonKey();
			h["road"].Bool() = map.getTile(hero->visitablePos()).hasRoad();
			p["heroList"].Vector().push_back(h);
		}
		p["heroLevels"] = heroLevels;
		for(const auto & res : LIBRARY->resourceTypeHandler->getAllObjects())
			p["resources"][res.toResource()->getJsonKey()].Integer() = state.resources[res];
	}

	int neutralMines = 0;
	for(const auto * mine : map.getObjects<CGMine>())
	{
		auto owner = mine->getOwner();
		JsonNode m;
		m["pos"].String() = mine->anchorPos().toString();
		m["resource"].String() = mine->producedResource.toResource()->getJsonKey();
		m["owner"].String() = owner.isValidPlayer() ? owner.toString() : "neutral";
		report["mineList"].Vector().push_back(m);
		if(owner.isValidPlayer() && perPlayer.count(owner))
		{
			perPlayer[owner]["mines"].Integer() += 1;
			perPlayer[owner]["mineTypes"][mine->producedResource.toResource()->getJsonKey()].Integer() += 1;
		}
		else
			neutralMines++;
	}
	report["neutralMines"].Integer() = neutralMines;
	// 2026-11-24 探路④：实际生效的各地形移动费用（模组补丁之后）
	for(const auto & terrain : LIBRARY->terrainTypeHandler->objects)
		if(terrain)
			report["terrainMoveCost"][terrain->getJsonKey()].Integer() = terrain->moveCost;
	for(auto & [color, p] : perPlayer)
		report["players"].Vector().push_back(p);
	return report;
}
}

int main(int argc, char ** argv)
{
	try
	{
		if(argc < 3)
		{
			std::cerr << "Usage: ai30_tool gen TEMPLATE SIZE SEED PLAYERS OUT.vmap LOG.txt | ai30_tool stats SAVE LOG.txt | ai30_tool list LOG.txt\n";
			return 2;
		}
		std::string mode = argv[1];
		std::string log;
		if(mode == "gen" && argc >= 8)
			log = argv[7];
		else if(mode == "stats" && argc >= 4)
			log = argv[3];
		else if(mode == "list")
			log = argv[2];
		else
			throw std::runtime_error("bad arguments");

		CConsoleHandler console;
		CBasicLogConfigurator logConfig(boost::filesystem::path(log), &console);
		logConfig.configureDefault();
		GameLibrary library;
		LIBRARY = &library;
		// 环境变量 AI30_MODS（逗号分隔）可额外启用模组，读带修仙模组的存档时要和开局时一致
		std::vector<std::string> mods = {"vcmi"};
		if(const char * extra = std::getenv("AI30_MODS"))
		{
			std::vector<std::string> parts;
			boost::split(parts, std::string(extra), boost::is_any_of(","));
			for(const auto & m : parts)
				if(!m.empty())
					mods.push_back(m);
		}
		library.initializeFilesystem(false, false, mods);
		library.initializeLibrary();

		JsonNode report;
		if(mode == "gen")
			report = generate(argv[2], std::stoi(argv[3]), std::stoi(argv[4]), std::stoi(argv[5]), argv[6]);
		else if(mode == "stats")
			report = stats(argv[2]);
		else
			report = listTemplates();
		writeReport(log + ".report.json", report);
		std::cout << report.toString() << std::endl;
		logConfig.deconfigure();
		return 0;
	}
	catch(const std::exception & e)
	{
		std::cerr << "ai30_tool failed: " << e.what() << '\n';
		return 1;
	}
}
