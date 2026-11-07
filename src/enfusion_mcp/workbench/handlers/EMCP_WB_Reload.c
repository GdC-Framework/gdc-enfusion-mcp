/**
 * EMCP_WB_Reload.c - Script and plugin reload handler (enfusion-py version)
 *
 * target = "scripts": Script Editor > Build > Compile and Reload Scripts (Shift+F7)
 * target = "plugins": World Editor > Plugins > Settings > Reload Scripts (Ctrl+Shift+R),
 *                     which reloads the Workbench scripts (plugins, tools, these handlers)
 * target = "both"   : both, scripts first
 * Menu paths come from the BI wiki ("Script Editor", "World Editor Plugin" pages).
 * The former version tried guessed menu paths ("Script > Compile", "Build > Compile All"...)
 * that do not exist, and answered "compilation triggered" even when nothing ran.
 *
 * Called via NET API TCP protocol: APIFunc = "EMCP_WB_Reload"
 */

class EMCP_WB_ReloadRequest : JsonApiStruct
{
	string target;

	void EMCP_WB_ReloadRequest()
	{
		RegV("target");
	}
}

class EMCP_WB_ReloadResponse : JsonApiStruct
{
	string status;
	string message;
	bool scripts;
	bool plugins;

	void EMCP_WB_ReloadResponse()
	{
		RegV("status");
		RegV("message");
		RegV("scripts");
		RegV("plugins");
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
		EMCP_WB_ReloadRequest req = EMCP_WB_ReloadRequest.Cast(request);
		EMCP_WB_ReloadResponse resp = new EMCP_WB_ReloadResponse();

		string target = req.target;
		if (target == "")
			target = "scripts";
		if (target != "scripts" && target != "plugins" && target != "both")
		{
			resp.status = "error";
			resp.message = "Unknown target: " + target + ". Valid: scripts, plugins, both";
			return resp;
		}

		string failed = "";

		if (target == "scripts" || target == "both")
		{
			ScriptEditor scriptEditor = Workbench.GetModule(ScriptEditor);
			if (scriptEditor)
			{
				array<string> scriptMenu = {};
				scriptMenu.Insert("Build");
				scriptMenu.Insert("Compile and Reload Scripts");
				resp.scripts = scriptEditor.ExecuteAction(scriptMenu);
			}
			if (!resp.scripts)
				failed += "Script Editor 'Build > Compile and Reload Scripts' did not run. ";
		}

		if (target == "plugins" || target == "both")
		{
			WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
			if (worldEditor)
			{
				array<string> pluginMenu = {};
				pluginMenu.Insert("Plugins");
				pluginMenu.Insert("Settings");
				pluginMenu.Insert("Reload Scripts");
				resp.plugins = worldEditor.ExecuteAction(pluginMenu);
			}
			if (!resp.plugins)
				failed += "World Editor 'Plugins > Settings > Reload Scripts' did not run. ";
		}

		if (failed != "")
		{
			resp.status = "error";
			resp.message = failed;
			return resp;
		}
		resp.status = "ok";
		resp.message = "Reload started (" + target + ")";
		return resp;
	}
}
