/**
 * GDC_EMCP_WB_Reload.c - Script reload handler (gdc-enfusion-mcp version)
 *
 * scripts = "game" (default): World Editor > Game > Reload Game Scripts (the action named
 *   "Reload Game Scripts" in Workbench's shortcut settings).
 * scripts = "workbench": World Editor > Plugins > Settings > Reload WB Scripts (the action named
 *   "Reload Workbench Scripts" in the shortcut settings, label taken from the wiki page
 *   "Script Editor Plugin"). It also reloads the Workbench plugins and tools.
 * Both menu paths were checked live on Workbench 1.9 through WorldEditor.ExecuteAction on
 * 07/11/2026. The former version tried guessed menu paths ("Script > Compile",
 * "Build > Compile All"...) that do not exist, and answered "compilation triggered" even when
 * nothing ran.
 *
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_Reload"
 */

class GDC_EMCP_WB_ReloadRequest : JsonApiStruct
{
	string scripts;

	void GDC_EMCP_WB_ReloadRequest()
	{
		RegV("scripts");
	}
}

class GDC_EMCP_WB_ReloadResponse : JsonApiStruct
{
	string status;
	string message;

	void GDC_EMCP_WB_ReloadResponse()
	{
		RegV("status");
		RegV("message");
	}
}

class GDC_EMCP_WB_Reload : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_ReloadRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_ReloadRequest req = GDC_EMCP_WB_ReloadRequest.Cast(request);
		GDC_EMCP_WB_ReloadResponse resp = new GDC_EMCP_WB_ReloadResponse();

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		if (!worldEditor)
		{
			resp.status = "error";
			resp.message = "WorldEditor module not available";
			return resp;
		}

		array<string> menuPath = {};
		string label;
		if (req.scripts == "" || req.scripts == "game")
		{
			menuPath.Insert("Game");
			menuPath.Insert("Reload Game Scripts");
			label = "Game > Reload Game Scripts";
		}
		else if (req.scripts == "workbench")
		{
			menuPath.Insert("Plugins");
			menuPath.Insert("Settings");
			menuPath.Insert("Reload WB Scripts");
			label = "Plugins > Settings > Reload WB Scripts";
		}
		else
		{
			resp.status = "error";
			resp.message = "scripts must be 'game' or 'workbench', not '" + req.scripts + "'";
			return resp;
		}

		if (!worldEditor.ExecuteAction(menuPath))
		{
			resp.status = "error";
			resp.message = "World Editor '" + label + "' did not run";
			return resp;
		}

		resp.status = "ok";
		resp.message = "Reload started (World Editor > " + label + ")";
		return resp;
	}
}
