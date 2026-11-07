/**
 * GDC_EMCP_WB_Resources.c - Resource operations handler
 *
 * Actions: register, rebuild, open
 * Uses the ResourceManager Workbench module.
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_Resources"
 */

class GDC_EMCP_WB_ResourcesRequest : JsonApiStruct
{
	string action;
	string path;
	bool buildRuntime;
	string configuration;

	void GDC_EMCP_WB_ResourcesRequest()
	{
		RegV("action");
		RegV("path");
		RegV("buildRuntime");
		RegV("configuration");
	}
}

class GDC_EMCP_WB_ResourcesResponse : JsonApiStruct
{
	string status;
	string message;
	string action;
	string path;

	void GDC_EMCP_WB_ResourcesResponse()
	{
		RegV("status");
		RegV("message");
		RegV("action");
		RegV("path");
	}
}

class GDC_EMCP_WB_Resources : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_ResourcesRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_ResourcesRequest req = GDC_EMCP_WB_ResourcesRequest.Cast(request);
		GDC_EMCP_WB_ResourcesResponse resp = new GDC_EMCP_WB_ResourcesResponse();
		resp.action = req.action;
		resp.path = req.path;

		if (req.path == "")
		{
			resp.status = "error";
			resp.message = "path parameter required";
			return resp;
		}

		ResourceManager resMgr = Workbench.GetModule(ResourceManager);
		if (!resMgr)
		{
			resp.status = "error";
			resp.message = "ResourceManager module not available";
			return resp;
		}

		if (req.action == "register")
		{
			bool result = resMgr.RegisterResourceFile(req.path, req.buildRuntime);
			resp.status = "ok";
			if (result)
				resp.message = "Resource registered: " + req.path;
			else
				resp.message = "RegisterResourceFile returned false for: " + req.path;
		}
		else if (req.action == "rebuild")
		{
			// The configuration is a platform of the .meta (PC, HEADLESS...). Checked live on
			// 07/11/2026: an empty one makes the build fail ("Cannot find metafile configuration").
			// RebuildResourceFile returns nothing: the outcome is only in the Workbench console.
			string configuration = req.configuration;
			if (configuration == "")
				configuration = "PC";
			resMgr.RebuildResourceFile(req.path, configuration, false);
			resp.status = "ok";
			resp.message = "Rebuild started (" + configuration + ") for: " + req.path
				+ ". The result (built or failed) is only shown in the Workbench console.";
		}
		else if (req.action == "open")
		{
			bool result = resMgr.SetOpenedResource(req.path);
			resp.status = "ok";
			if (result)
				resp.message = "Opened resource: " + req.path;
			else
				resp.message = "SetOpenedResource returned false for: " + req.path;
		}
		else
		{
			resp.status = "error";
			resp.message = "Unknown action: " + req.action + ". Valid: register, rebuild, open";
		}

		return resp;
	}
}
