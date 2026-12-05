/**
 * GDC_EMCP_WB_ExecuteAction.c - Run one World Editor menu action
 *
 * DEBUG TOOL, NOT INSTALLED BY wb_handlers_install. It can trigger any menu
 * (select all, delete, save...). The safeguard is on the AI side: before each
 * call, Claude must warn the user explicitly and wait for their confirmation
 * (rule in the project's and the user's CLAUDE.md). Every request is also
 * printed to the Workbench console, with its outcome, so that it can be traced.
 * See README.md in this folder for when and how to use it.
 *
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_ExecuteAction"
 * Request: menuPath = comma-separated menu path, e.g. "Plugins,Settings,Reload WB Scripts"
 */

class GDC_EMCP_WB_ExecuteActionRequest : JsonApiStruct
{
	string menuPath;

	void GDC_EMCP_WB_ExecuteActionRequest()
	{
		RegV("menuPath");
	}
}

class GDC_EMCP_WB_ExecuteActionResponse : JsonApiStruct
{
	string status;
	string menuPath;
	string message;

	void GDC_EMCP_WB_ExecuteActionResponse()
	{
		RegV("status");
		RegV("menuPath");
		RegV("message");
	}
}

class GDC_EMCP_WB_ExecuteAction : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_ExecuteActionRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_ExecuteActionRequest req = GDC_EMCP_WB_ExecuteActionRequest.Cast(request);
		GDC_EMCP_WB_ExecuteActionResponse resp = new GDC_EMCP_WB_ExecuteActionResponse();
		resp.menuPath = req.menuPath;
		Print("[GDC_EnfusionMCP] ExecuteAction requested through the Net API: '" + req.menuPath + "'", LogLevel.WARNING);

		// Split menuPath on commas
		array<string> parts = {};
		string remaining = req.menuPath;
		int commaIdx = remaining.IndexOf(",");
		while (commaIdx >= 0)
		{
			string part = remaining.Substring(0, commaIdx);
			part.Trim();
			if (part.Length() > 0)
				parts.Insert(part);
			remaining = remaining.Substring(commaIdx + 1, remaining.Length() - commaIdx - 1);
			commaIdx = remaining.IndexOf(",");
		}
		remaining.Trim();
		if (remaining.Length() > 0)
			parts.Insert(remaining);

		if (parts.Count() == 0)
		{
			resp.status = "error";
			resp.message = "menuPath required (comma-separated, e.g. 'Edit,Select All')";
			Print("[GDC_EnfusionMCP] ExecuteAction refused: empty menu path", LogLevel.WARNING);
			return resp;
		}

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		if (!worldEditor)
		{
			resp.status = "error";
			resp.message = "WorldEditor module not available";
			return resp;
		}

		string shown = parts[0];
		for (int i = 1; i < parts.Count(); i++)
			shown += " > " + parts[i];

		bool result = worldEditor.ExecuteAction(parts);
		resp.status = "ok";
		if (result)
			resp.message = "Action executed: " + shown;
		else
			resp.message = "ExecuteAction returned false (the action may not exist or is unavailable): " + shown;
		Print("[GDC_EnfusionMCP] " + resp.message, LogLevel.WARNING);
		return resp;
	}
}
