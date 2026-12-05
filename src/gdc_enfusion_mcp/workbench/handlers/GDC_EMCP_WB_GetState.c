/**
 * GDC_EMCP_WB_GetState.c - Full state snapshot handler
 *
 * Returns a comprehensive snapshot of the current Workbench/WorldEditor state.
 * No request parameters needed.
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_GetState"
 */

class GDC_EMCP_WB_GetStateRequest : JsonApiStruct
{
	void GDC_EMCP_WB_GetStateRequest()
	{
		// No request parameters
	}
}

class GDC_EMCP_WB_GetStateResponse : JsonApiStruct
{
	string status;
	string message;
	string mode;
	int entityCount;
	int selectedCount;
	int currentSubScene;
	bool isPrefabEditMode;
	string boundsMin;
	string boundsMax;
	string worldPath;

	// Selected entity names
	ref array<string> m_aSelectedNames;

	void GDC_EMCP_WB_GetStateResponse()
	{
		RegV("status");
		RegV("message");
		RegV("mode");
		RegV("entityCount");
		RegV("selectedCount");
		RegV("currentSubScene");
		RegV("isPrefabEditMode");
		RegV("boundsMin");
		RegV("boundsMax");
		RegV("worldPath");

		m_aSelectedNames = {};
	}

	override void OnPack()
	{
		StartArray("selectedNames");
		for (int i = 0; i < m_aSelectedNames.Count(); i++)
		{
			StoreString("", m_aSelectedNames[i]);
		}
		EndArray();
	}
}

class GDC_EMCP_WB_GetState : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_GetStateRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_GetStateResponse resp = new GDC_EMCP_WB_GetStateResponse();

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		if (!worldEditor)
		{
			resp.status = "ok";
			resp.mode = "no_world_editor";
			resp.message = "WorldEditor module not loaded";
			return resp;
		}

		// Checked live on 07/11/2026: the editor API stays available while playing, and is
		// missing when no world is open. Game.InPlayMode() tells the game mode apart.
		WorldEditorAPI api = worldEditor.GetApi();
		if (GetGame() && GetGame().InPlayMode())
		{
			resp.status = "ok";
			resp.mode = "game";
			resp.message = "In game mode (wb_editor stop returns to the editor)";
			return resp;
		}
		if (!api)
		{
			resp.status = "ok";
			resp.mode = "no_world";
			resp.message = "No world open in the World Editor (WorldEditorAPI not available)";

			// Still get terrain bounds from WorldEditor
			vector bMin, bMax;
			if (worldEditor.GetTerrainBounds(bMin, bMax))
			{
				resp.boundsMin = bMin[0].ToString() + " " + bMin[1].ToString() + " " + bMin[2].ToString();
				resp.boundsMax = bMax[0].ToString() + " " + bMax[1].ToString() + " " + bMax[2].ToString();
			}

			return resp;
		}

		// Edit mode - collect full state
		resp.mode = "edit";
		resp.entityCount = api.GetEditorEntityCount();
		resp.selectedCount = api.GetSelectedEntitiesCount();
		resp.currentSubScene = api.GetCurrentSubScene();
		resp.isPrefabEditMode = worldEditor.IsPrefabEditMode();

		// gdc-enfusion-mcp: file of the open world, so that it can be backed up before a save
		string openWorldPath;
		api.GetWorldPath(openWorldPath);
		resp.worldPath = openWorldPath;

		// Terrain bounds
		vector bMin, bMax;
		if (worldEditor.GetTerrainBounds(bMin, bMax))
		{
			resp.boundsMin = bMin[0].ToString() + " " + bMin[1].ToString() + " " + bMin[2].ToString();
			resp.boundsMax = bMax[0].ToString() + " " + bMax[1].ToString() + " " + bMax[2].ToString();
		}

		// Selected entity names (cap at 50)
		int maxSel = resp.selectedCount;
		if (maxSel > 50)
			maxSel = 50;

		for (int i = 0; i < maxSel; i++)
		{
			IEntitySource selSrc = api.GetSelectedEntity(i);
			if (selSrc)
				resp.m_aSelectedNames.Insert(selSrc.GetName());
			else
				resp.m_aSelectedNames.Insert("");
		}

		resp.status = "ok";
		resp.message = "State snapshot: " + resp.entityCount.ToString() + " entities, " + resp.selectedCount.ToString() + " selected";

		return resp;
	}
}
