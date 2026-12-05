/**
 * GDC_EMCP_WB_Localization.c - Localization editor handler (gdc-enfusion-mcp version)
 *
 * Actions: open, getTable, insert, delete, modify, save
 * Uses the LocalizationEditor Workbench module.
 * - open: opens a string table (.st) in the Localization Editor (path = resource path).
 * - getTable: lists items (Id + variables set on the item), with offset/limit.
 * - insert / delete / modify: edit the open table (undoable until saved).
 * - save: writes the open table to its file (the caller backs the file up first).
 * Items are read through the "Items" object array of the table (former version
 * walked the container children only, and getTable returned a count only).
 *
 * Called via NET API TCP protocol: APIFunc = "GDC_EMCP_WB_Localization"
 */

class GDC_EMCP_WB_LocalizationRequest : JsonApiStruct
{
	string action;
	string itemId;
	string property;
	string value;
	string path;
	int offset;
	int limit;

	void GDC_EMCP_WB_LocalizationRequest()
	{
		RegV("action");
		RegV("itemId");
		RegV("property");
		RegV("value");
		RegV("path");
		RegV("offset");
		RegV("limit");
		limit = 100;
	}
}

class GDC_EMCP_WB_LocalizationResponse : JsonApiStruct
{
	string status;
	string message;
	string action;
	string itemId;
	int tableItemCount;

	ref array<string> m_aItemIds;
	ref array<string> m_aItemValues;

	void GDC_EMCP_WB_LocalizationResponse()
	{
		RegV("status");
		RegV("message");
		RegV("action");
		RegV("itemId");
		RegV("tableItemCount");
		m_aItemIds = {};
		m_aItemValues = {};
	}

	override void OnPack()
	{
		if (m_aItemIds.Count() > 0)
		{
			StartArray("items");
			for (int i = 0; i < m_aItemIds.Count(); i++)
			{
				StartObject("");
				StoreString("id", m_aItemIds[i]);
				StoreString("values", m_aItemValues[i]);
				EndObject();
			}
			EndArray();
		}
	}
}

class GDC_EMCP_WB_Localization : NetApiHandler
{
	//! Number of items of the table (Items object array, else container children).
	static int ItemCount(BaseContainer table)
	{
		BaseContainerList items = table.GetObjectArray("Items");
		if (items)
			return items.Count();
		return table.GetNumChildren();
	}

	static BaseContainer ItemAt(BaseContainer table, int i)
	{
		BaseContainerList items = table.GetObjectArray("Items");
		if (items)
			return items.Get(i);
		return table.GetChild(i);
	}

	static BaseContainer FindItem(BaseContainer table, string itemId)
	{
		int count = ItemCount(table);
		for (int i = 0; i < count; i++)
		{
			BaseContainer item = ItemAt(table, i);
			if (!item)
				continue;
			string id;
			if (item.Get("Id", id) && id == itemId)
				return item;
		}
		return null;
	}

	//! "Var=value; Var2=value2" for the variables set directly on the item (Id excluded).
	static string ItemValues(BaseContainer item)
	{
		string result = "";
		int numVars = item.GetNumVars();
		for (int v = 0; v < numVars; v++)
		{
			string varName = item.GetVarName(v);
			if (varName == "Id" || !item.IsVariableSetDirectly(varName))
				continue;
			string varVal;
			item.Get(varName, varVal);
			if (result != "")
				result += "; ";
			result += varName + "=" + varVal;
		}
		return result;
	}

	override JsonApiStruct GetRequest()
	{
		return new GDC_EMCP_WB_LocalizationRequest();
	}

	override JsonApiStruct GetResponse(JsonApiStruct request)
	{
		GDC_EMCP_WB_LocalizationRequest req = GDC_EMCP_WB_LocalizationRequest.Cast(request);
		GDC_EMCP_WB_LocalizationResponse resp = new GDC_EMCP_WB_LocalizationResponse();
		resp.action = req.action;
		resp.itemId = req.itemId;

		LocalizationEditor locEditor = Workbench.GetModule(LocalizationEditor);
		if (!locEditor)
		{
			resp.status = "error";
			resp.message = "LocalizationEditor module not available";
			return resp;
		}

		if (req.action == "open")
		{
			if (req.path == "")
			{
				resp.status = "error";
				resp.message = "path parameter required for open action";
				return resp;
			}
			if (!locEditor.SetOpenedResource(req.path))
			{
				resp.status = "error";
				resp.message = "SetOpenedResource returned false for: " + req.path;
				return resp;
			}
			resp.status = "ok";
			resp.message = "Opened string table: " + req.path;
			return resp;
		}

		BaseContainer table = locEditor.GetTable();
		if (!table)
		{
			resp.status = "error";
			resp.message = "No string table open in the Localization Editor (use the open action)";
			return resp;
		}
		resp.tableItemCount = ItemCount(table);

		if (req.action == "getTable")
		{
			int last = req.offset + req.limit;
			if (last > resp.tableItemCount)
				last = resp.tableItemCount;
			for (int i = req.offset; i < last; i++)
			{
				BaseContainer item = ItemAt(table, i);
				if (!item)
					continue;
				string id;
				item.Get("Id", id);
				resp.m_aItemIds.Insert(id);
				resp.m_aItemValues.Insert(ItemValues(item));
			}
			resp.status = "ok";
			resp.message = "String table has " + resp.tableItemCount.ToString() + " items";
		}
		else if (req.action == "insert")
		{
			if (req.itemId == "")
			{
				resp.status = "error";
				resp.message = "itemId parameter required for insert action";
				return resp;
			}
			if (FindItem(table, req.itemId))
			{
				resp.status = "error";
				resp.message = "Item already exists: " + req.itemId;
				return resp;
			}
			locEditor.BeginModify("Insert item via NetAPI");
			BaseContainer newItem = locEditor.InsertItem(req.itemId, true, true);
			locEditor.EndModify();
			if (!newItem)
			{
				resp.status = "error";
				resp.message = "InsertItem returned null for: " + req.itemId;
				return resp;
			}
			resp.status = "ok";
			resp.message = "Localization item inserted: " + req.itemId;
		}
		else if (req.action == "delete")
		{
			if (req.itemId == "" || !FindItem(table, req.itemId))
			{
				resp.status = "error";
				resp.message = "Localization item not found: " + req.itemId;
				return resp;
			}
			locEditor.BeginModify("Delete item via NetAPI");
			locEditor.DeleteItem(req.itemId);
			locEditor.EndModify();
			resp.status = "ok";
			resp.message = "Localization item deleted: " + req.itemId;
		}
		else if (req.action == "modify")
		{
			if (req.itemId == "" || req.property == "")
			{
				resp.status = "error";
				resp.message = "itemId and property parameters required for modify action";
				return resp;
			}
			BaseContainer itemContainer = FindItem(table, req.itemId);
			if (!itemContainer)
			{
				resp.status = "error";
				resp.message = "Localization item not found: " + req.itemId;
				return resp;
			}
			int varIdx = itemContainer.GetVarIndex(req.property);
			if (varIdx < 0)
			{
				resp.status = "error";
				resp.message = "Property not found: " + req.property;
				return resp;
			}
			locEditor.BeginModify("Modify property via NetAPI");
			locEditor.ModifyProperty(itemContainer, varIdx, req.value);
			locEditor.EndModify();
			resp.status = "ok";
			resp.message = "Property '" + req.property + "' set to '" + req.value + "' on item: " + req.itemId;
		}
		else if (req.action == "save")
		{
			if (!locEditor.Save())
			{
				resp.status = "error";
				resp.message = "Save returned false";
				return resp;
			}
			resp.status = "ok";
			resp.message = "String table saved";
		}
		else
		{
			resp.status = "error";
			resp.message = "Unknown action: " + req.action + ". Valid: open, getTable, insert, delete, modify, save";
		}

		return resp;
	}
}
