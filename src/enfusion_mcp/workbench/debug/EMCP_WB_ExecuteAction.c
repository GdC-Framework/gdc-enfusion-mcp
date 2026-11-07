/**
 * EMCP_WB_ExecuteAction.c - Run one World Editor menu action, after the user confirms it in Workbench
 *
 * DEBUG TOOL, NOT INSTALLED BY wb_handlers_install. It can trigger any menu
 * (select all, delete, save...), so it never runs silently:
 *   - every request is printed to the Workbench console, with its outcome;
 *   - a modal dialog shows the menu path and runs it only on "Execute";
 *     "Cancel" (the default button) or closing the dialog refuses it.
 * The caller must wait for the user: use a Net API timeout of a few minutes.
 * See README.md in this folder for when and how to use it.
 *
 * Called via NET API TCP protocol: APIFunc = "EMCP_WB_ExecuteAction"
 * Request: menuPath = comma-separated menu path, e.g. "Plugins,Settings,Reload WB Scripts"
 */

class EMCP_WB_ExecuteActionRequest : JsonApiStruct
{
	string menuPath;

	void EMCP_WB_ExecuteActionRequest()
	{
		RegV("menuPath");
	}
}

class EMCP_WB_ExecuteActionResponse : JsonApiStruct
{
	string status;
	string menuPath;
	string message;

	void EMCP_WB_ExecuteActionResponse()
	{
		RegV("status");
		RegV("menuPath");
		RegV("message");
	}
}

// Buttons of the confirmation dialog; Workbench.ScriptDialog returns the clicked button's value.
class EMCP_WB_ExecuteActionConfirm
{
	[ButtonAttribute("Execute")]
	bool Execute()
	{
		return true;
	}

	[ButtonAttribute("Cancel", true)]
	bool Cancel()
	{
		return false;
	}
}

class EMCP_WB_ExecuteAction : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new EMCP_WB_ExecuteActionRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		EMCP_WB_ExecuteActionRequest req = EMCP_WB_ExecuteActionRequest.Cast(request);
		EMCP_WB_ExecuteActionResponse resp = new EMCP_WB_ExecuteActionResponse();
		resp.menuPath = req.menuPath;
		Print("[EnfusionMCP] ExecuteAction requested through the Net API: '" + req.menuPath + "'", LogLevel.WARNING);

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
			Print("[EnfusionMCP] ExecuteAction refused: empty menu path", LogLevel.WARNING);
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

		EMCP_WB_ExecuteActionConfirm confirm = new EMCP_WB_ExecuteActionConfirm();
		string text = "A Net API client (EnfusionMCP debug tool) asks to run this World Editor menu:\n\n    " + shown
			+ "\n\nRun it only if you asked for it. Cancel refuses it.";
		if (!Workbench.ScriptDialog("EnfusionMCP - run a menu action?", text, confirm))
		{
			resp.status = "error";
			resp.message = "Refused by the user in Workbench: " + shown;
			Print("[EnfusionMCP] ExecuteAction refused by the user: " + shown, LogLevel.WARNING);
			return resp;
		}

		bool result = worldEditor.ExecuteAction(parts);
		resp.status = "ok";
		if (result)
			resp.message = "Action executed: " + shown;
		else
			resp.message = "ExecuteAction returned false (the action may not exist or is unavailable): " + shown;
		Print("[EnfusionMCP] ExecuteAction confirmed by the user, " + resp.message, LogLevel.WARNING);
		return resp;
	}
}
