/**
 * GDC_EMCP_WB_ShapePoints.c - Read-only: points of a named polyline or spline shape, as computed by the engine.
 *
 * Returns, in world coordinates:
 *   anchors : the shape's points (GetPointsPositions)
 *   points  : the tesselated outline (GenerateTesselatedShape), i.e. the curve the engine draws
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_ShapePoints"
 */

class GDC_EMCP_WB_ShapePointsRequest : JsonApiStruct
{
	string entityName;

	void GDC_EMCP_WB_ShapePointsRequest()
	{
		RegV("entityName");
	}
}

class GDC_EMCP_WB_ShapePointsResponse : JsonApiStruct
{
	string status;
	string message;
	string className;
	bool isClosed;

	ref array<vector> m_aAnchors;
	ref array<vector> m_aPoints;

	void GDC_EMCP_WB_ShapePointsResponse()
	{
		RegV("status");
		RegV("message");
		RegV("className");
		RegV("isClosed");
		m_aAnchors = {};
		m_aPoints = {};
	}

	void StoreVectors(string name, array<vector> values)
	{
		StartArray(name);
		foreach (vector v : values)
		{
			StartObject("");
			StoreFloat("x", v[0]);
			StoreFloat("y", v[1]);
			StoreFloat("z", v[2]);
			EndObject();
		}
		EndArray();
	}

	override void OnPack()
	{
		StoreVectors("anchors", m_aAnchors);
		StoreVectors("points", m_aPoints);
	}
}

class GDC_EMCP_WB_ShapePoints : NetApiHandler
{
	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_ShapePointsRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_ShapePointsRequest req = GDC_EMCP_WB_ShapePointsRequest.Cast(request);
		GDC_EMCP_WB_ShapePointsResponse resp = new GDC_EMCP_WB_ShapePointsResponse();

		WorldEditor worldEditor = Workbench.GetModule(WorldEditor);
		WorldEditorAPI api;
		if (worldEditor)
			api = worldEditor.GetApi();
		if (!api)
		{
			resp.status = "error";
			resp.message = "No world open in the World Editor";
			return resp;
		}
		if (req.entityName == "")
		{
			resp.status = "error";
			resp.message = "entityName required";
			return resp;
		}

		IEntitySource found;
		int count = api.GetEditorEntityCount();
		for (int i = 0; i < count; i++)
		{
			IEntitySource src = api.GetEditorEntity(i);
			if (src && src.GetName() == req.entityName)
			{
				found = src;
				break;
			}
		}
		if (!found)
		{
			resp.status = "error";
			resp.message = "Entity not found: " + req.entityName;
			return resp;
		}

		ShapeEntity shape = ShapeEntity.Cast(api.SourceToEntity(found));
		if (!shape)
		{
			resp.status = "error";
			resp.message = req.entityName + " is not a shape (" + found.GetClassName() + ")";
			return resp;
		}

		array<vector> pts = {};
		shape.GetPointsPositions(pts);
		foreach (vector p : pts)
			resp.m_aAnchors.Insert(shape.CoordToParent(p));
		pts.Clear();
		shape.GenerateTesselatedShape(pts);
		foreach (vector q : pts)
			resp.m_aPoints.Insert(shape.CoordToParent(q));

		resp.className = found.GetClassName();
		resp.isClosed = shape.IsClosed();
		resp.status = "ok";
		resp.message = resp.m_aAnchors.Count().ToString() + " anchors, " + resp.m_aPoints.Count().ToString() + " tesselated points";
		return resp;
	}
}
