/**
 * GDC_EMCP_WB_Prefabs.c - Prefab operations handler
 *
 * Actions: createTemplate, save, getAncestor
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_Prefabs"
 */

class GDC_EMCP_WB_PrefabsRequest : JsonApiStruct
{
	string action;
	string entityName;
	string templatePath;

	void GDC_EMCP_WB_PrefabsRequest()
	{
		RegV("action");
		RegV("entityName");
		RegV("templatePath");
	}
}

class GDC_EMCP_WB_PrefabsResponse : JsonApiStruct
{
	string status;
	string message;
	string action;
	string entityName;
	string ancestorPath;

	void GDC_EMCP_WB_PrefabsResponse()
	{
		RegV("status");
		RegV("message");
		RegV("action");
		RegV("entityName");
		RegV("ancestorPath");
	}
}

class GDC_EMCP_WB_Prefabs : NetApiHandler
{
	//------------------------------------------------------------------------------------------------
	static IEntitySource FindEntityByName(WorldEditorAPI api, string name)
	{
		int count = api.GetEditorEntityCount();
		for (int i = 0; i < count; i++)
		{
			IEntitySource candidate = api.GetEditorEntity(i);
			if (candidate && candidate.GetName() == name)
				return candidate;
		}
		return null;
	}

	//------------------------------------------------------------------------------------------------
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_PrefabsRequest();
	}

	//------------------------------------------------------------------------------------------------
	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_PrefabsRequest req = GDC_EMCP_WB_PrefabsRequest.Cast(request);
		GDC_EMCP_WB_PrefabsResponse resp = new GDC_EMCP_WB_PrefabsResponse();
		resp.action = req.action;
		resp.entityName = req.entityName;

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

		if (req.action == "createTemplate")
		{
			if (req.entityName == "" || req.templatePath == "")
			{
				resp.status = "error";
				resp.message = "entityName and templatePath required for createTemplate";
				return resp;
			}

			IEntitySource entSrc = FindEntityByName(api, req.entityName);
			if (!entSrc)
			{
				resp.status = "error";
				resp.message = "Entity not found: " + req.entityName;
				return resp;
			}

			api.BeginEntityAction("Create template via NetAPI");
			bool result = api.CreateEntityTemplate(entSrc, req.templatePath);
			api.EndEntityAction();

			if (result)
			{
				resp.status = "ok";
				resp.message = "Template created at: " + req.templatePath;
			}
			else
			{
				resp.status = "error";
				resp.message = "CreateEntityTemplate returned false";
			}
		}
		else if (req.action == "save")
		{
			if (req.entityName == "")
			{
				resp.status = "error";
				resp.message = "entityName required for save action";
				return resp;
			}

			IEntitySource entSrc = FindEntityByName(api, req.entityName);
			if (!entSrc)
			{
				resp.status = "error";
				resp.message = "Entity not found: " + req.entityName;
				return resp;
			}

			bool result = api.SaveEntityTemplate(entSrc);
			if (result)
			{
				resp.status = "ok";
				resp.message = "Entity template saved for: " + req.entityName;
			}
			else
			{
				resp.status = "error";
				resp.message = "SaveEntityTemplate returned false (entity may not be a template instance)";
			}
		}
		else if (req.action == "getAncestor")
		{
			if (req.entityName == "")
			{
				resp.status = "error";
				resp.message = "entityName required for getAncestor action";
				return resp;
			}

			IEntitySource entSrc = FindEntityByName(api, req.entityName);
			if (!entSrc)
			{
				resp.status = "error";
				resp.message = "Entity not found: " + req.entityName;
				return resp;
			}

			BaseContainer ancestor = entSrc.GetAncestor();
			if (ancestor)
			{
				resp.ancestorPath = ancestor.GetResourceName();
				resp.status = "ok";
				resp.message = "Ancestor prefab: " + resp.ancestorPath;
			}
			else
			{
				resp.ancestorPath = "";
				resp.status = "ok";
				resp.message = "Entity has no ancestor (not a prefab instance)";
			}
		}
		else
		{
			resp.status = "error";
			resp.message = "Unknown action: " + req.action + ". Valid: createTemplate, save, getAncestor";
		}

		return resp;
	}
}
