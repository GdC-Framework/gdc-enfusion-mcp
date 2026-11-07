/**
 * EMCP_WB_Reload.c - Game scripts reload handler (enfusion-py version)
 *
 * Runs World Editor > Game > Reload Game Scripts (the action named "Reload Game Scripts"
 * in Workbench's shortcut settings). The menu path was checked live on Workbench 1.9
 * through WorldEditor.ExecuteAction on 07/11/2026.
 * The former version tried guessed menu paths ("Script > Compile", "Build > Compile All"...)
 * that do not exist, and answered "compilation triggered" even when nothing ran.
 * Reloading the Workbench scripts (plugins) is not offered: its menu path is unknown.
 *
 * Called via NET API TCP protocol: APIFunc = "EMCP_WB_Reload"
 */

class EMCP_WB_ReloadRequest : JsonApiStruct
{
	void EMCP_WB_ReloadRequest()
	{
	}
}

class EMCP_WB_ReloadResponse : JsonApiStruct
{
	string status;
	string message;

	void EMCP_WB_ReloadResponse()
	{
		RegV("status");
		RegV("message");
	}
}

class EMCP_WB_Reload : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new EMCP_WB_ReloadRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		EMCP_WB_ReloadResponse resp = new EMCP_WB_ReloadResponse();

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		if (!worldEditor)
		{
			resp.status = "error";
			resp.message = "WorldEditor module not available";
			return resp;
		}

		array<string> menuPath = {};
		menuPath.Insert("Game");
		menuPath.Insert("Reload Game Scripts");
		if (!worldEditor.ExecuteAction(menuPath))
		{
			resp.status = "error";
			resp.message = "World Editor 'Game > Reload Game Scripts' did not run";
			return resp;
		}

		resp.status = "ok";
		resp.message = "Game scripts reload started";
		return resp;
	}
}
