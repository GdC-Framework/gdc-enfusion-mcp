/**
 * GDC_EMCP_WB_Layers.c - Layer handler (gdc-enfusion-mcp version, WorldEditorAPI 1.9 sub-scene layers)
 *
 * Read actions : list, getActive, getEntityLayer
 * Write actions: create, createFolder, rename, delete, setActive, setParent, moveEntity
 * Layers and folders are identified by their path in the sub-scene (e.g. "default/MyLayer").
 * subScene < 0 means the current sub-scene.
 *
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_Layers"
 */

class GDC_EMCP_WB_LayersRequest : JsonApiStruct
{
	string action;
	int subScene;
	string entityName;
	string path;
	string name;
	string parentPath;

	void GDC_EMCP_WB_LayersRequest()
	{
		RegV("action");
		RegV("subScene");
		RegV("entityName");
		RegV("path");
		RegV("name");
		RegV("parentPath");
		subScene = -1;
	}
}

class GDC_EMCP_WB_LayersResponse : JsonApiStruct
{
	string status;
	string message;
	string action;
	int currentSubScene;
	int layerID;
	string path;
	string activeLayer;

	ref array<string> m_aPaths;
	ref array<int> m_aIds;
	ref array<bool> m_aVisible;
	ref array<int> m_aEntityCounts;

	void GDC_EMCP_WB_LayersResponse()
	{
		RegV("status");
		RegV("message");
		RegV("action");
		RegV("currentSubScene");
		RegV("layerID");
		RegV("path");
		RegV("activeLayer");

		m_aPaths = {};
		m_aIds = {};
		m_aVisible = {};
		m_aEntityCounts = {};
	}

	override void OnPack()
	{
		if (m_aPaths.Count() > 0)
		{
			StartArray("layers");
			for (int i = 0; i < m_aPaths.Count(); i++)
			{
				StartObject("");
				StoreString("path", m_aPaths[i]);
				StoreInteger("layerID", m_aIds[i]);
				StoreBoolean("visible", m_aVisible[i]);
				StoreInteger("entityCount", m_aEntityCounts[i]);
				EndObject();
			}
			EndArray();
		}
	}
}

class GDC_EMCP_WB_Layers : NetApiHandler
{
	static IEntitySource FindEntityByName(WorldEditorAPI api, string entityName)
	{
		int count = api.GetEditorEntityCount();
		for (int i = 0; i < count; i++)
		{
			IEntitySource candidate = api.GetEditorEntity(i);
			if (candidate && candidate.GetName() == entityName)
				return candidate;
		}
		return null;
	}

	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_LayersRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_LayersRequest req = GDC_EMCP_WB_LayersRequest.Cast(request);
		GDC_EMCP_WB_LayersResponse resp = new GDC_EMCP_WB_LayersResponse();
		resp.action = req.action;

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		if (!worldEditor)
		{
			resp.status = "error";
			resp.message = "WorldEditor module not available";
			return resp;
		}

		WorldEditorAPI api = worldEditor.GetApi();
		if (!api)
		{
			resp.status = "error";
			resp.message = "WorldEditorAPI not available";
			return resp;
		}

		int sub = req.subScene;
		if (sub < 0)
			sub = api.GetCurrentSubScene();
		resp.currentSubScene = sub;
		resp.activeLayer = api.GetActiveSubsceneLayer(sub);

		if (req.action == "list")
		{
			// Entity count per layer id
			map<int, int> counts = new map<int, int>();
			int entityCount = api.GetEditorEntityCount();
			for (int e = 0; e < entityCount; e++)
			{
				IEntitySource entSrc = api.GetEditorEntity(e);
				if (!entSrc || entSrc.GetSubScene() != sub)
					continue;
				int lid = entSrc.GetLayerID();
				if (counts.Contains(lid))
					counts.Set(lid, counts.Get(lid) + 1);
				else
					counts.Set(lid, 1);
			}

			array<string> paths = {};
			api.GetSubsceneFolders(sub, paths);
			foreach (string p : paths)
			{
				int id = api.GetSubsceneLayerId(sub, p);
				// A folder has no layer id of its own: GetSubsceneLayerId gives another layer's id
				// (0 for a top-level folder), whose path is not the folder's. Report it as -1.
				if (api.GetSubsceneLayerPath(sub, id) != p)
					id = -1;
				int n = 0;
				if (counts.Contains(id))
					n = counts.Get(id);
				resp.m_aPaths.Insert(p);
				resp.m_aIds.Insert(id);
				resp.m_aVisible.Insert(api.IsSubsceneLayerVisible(sub, p));
				resp.m_aEntityCounts.Insert(n);
			}
			resp.status = "ok";
			resp.message = "Found " + paths.Count().ToString() + " layers and folders";
		}
		else if (req.action == "getActive")
		{
			resp.status = "ok";
			resp.message = "Active layer: " + resp.activeLayer;
		}
		else if (req.action == "getEntityLayer" || req.action == "moveEntity")
		{
			if (req.entityName == "")
			{
				resp.status = "error";
				resp.message = "entityName required for " + req.action;
				return resp;
			}
			IEntitySource found = FindEntityByName(api, req.entityName);
			if (!found)
			{
				resp.status = "error";
				resp.message = "Entity not found: " + req.entityName;
				return resp;
			}
			if (req.action == "moveEntity")
			{
				if (req.path == "")
				{
					resp.status = "error";
					resp.message = "path (target layer) required for moveEntity";
					return resp;
				}
				api.BeginEntityAction("Move entity to layer via NetAPI");
				bool moved = api.SetEntitySubsceneLayer(sub, found, req.path);
				api.EndEntityAction();
				if (!moved)
				{
					resp.status = "error";
					resp.message = "SetEntitySubsceneLayer returned false for " + req.path;
					return resp;
				}
			}
			resp.layerID = found.GetLayerID();
			resp.path = api.GetEntitySubsceneLayer(sub, found);
			resp.status = "ok";
			resp.message = "Entity '" + req.entityName + "' is on layer " + resp.path;
		}
		else if (req.action == "create" || req.action == "createFolder")
		{
			if (req.name == "")
			{
				resp.status = "error";
				resp.message = "name required for " + req.action;
				return resp;
			}
			string created;
			if (req.action == "create")
				created = api.CreateSubsceneLayer(sub, req.name, req.parentPath);
			else
				created = api.CreateSubsceneFolder(sub, req.name, req.parentPath);
			if (created == "")
			{
				resp.status = "error";
				resp.message = req.action + " failed for '" + req.name + "' under '" + req.parentPath + "'";
				return resp;
			}
			resp.path = created;
			resp.status = "ok";
			resp.message = "Created " + created;
		}
		else if (req.action == "rename" || req.action == "delete" || req.action == "setActive" || req.action == "setParent")
		{
			if (req.path == "")
			{
				resp.status = "error";
				resp.message = "path required for " + req.action;
				return resp;
			}
			bool ok = true;
			if (req.action == "rename")
			{
				if (req.name == "")
				{
					resp.status = "error";
					resp.message = "name (new name) required for rename";
					return resp;
				}
				ok = api.RenameSubsceneFolder(sub, req.path, req.name);
			}
			else if (req.action == "delete")
				ok = api.DeleteSubsceneFolder(sub, req.path);
			else if (req.action == "setParent")
				ok = api.SetSubsceneFolderParent(sub, req.path, req.parentPath);
			else
				api.SetActiveSubsceneLayer(sub, req.path);

			if (!ok)
			{
				resp.status = "error";
				resp.message = req.action + " returned false for " + req.path;
				return resp;
			}
			resp.path = req.path;
			resp.activeLayer = api.GetActiveSubsceneLayer(sub);
			resp.status = "ok";
			resp.message = req.action + " done: " + req.path;
		}
		else
		{
			resp.status = "error";
			resp.message = "Unknown action: " + req.action + ". Valid: list, getActive, getEntityLayer, moveEntity, create, createFolder, rename, delete, setActive, setParent";
		}

		return resp;
	}
}
