extends RefCounted
class_name MCPCategoryRunner

## Shared helpers for per-category JustAMCP suites.
##
## Category membership comes from tests/mcp_tool_manifest.json, which is
## generated from the engine's tool sources by scripts/gen_manifest.py. Only
## read-only tools (names ending in a list, get, info, find, inspect, outline,
## status, current, errors, stack or frame-variable verb) are dispatched with
## placeholder arguments, so the generic sweep cannot mutate the test project.
## Mutating tools are exercised by explicit suites that use temporary paths.

const MCPTestAdapter = preload("res://tests/mcp_test_adapter.gd")
const MCPTestFixtures = preload("res://tests/mcp_test_fixtures.gd")

const MANIFEST_PATH := "res://tests/mcp_tool_manifest.json"
const READ_ONLY_PATTERN := "_(list|get|info|find|inspect|outline|status|current|errors|stack|frame_vars)(_|$)"


static func manifest_names(category: String) -> Array:
	var manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH))
	var names: Array = []
	for internal_name in manifest.get(category, []):
		names.append("blazium_" + str(internal_name))
	return names


static func read_only_names(category: String) -> Array:
	var regex := RegEx.create_from_string(READ_ONLY_PATTERN)
	var names: Array = []
	for full_name in manifest_names(category):
		if regex.search(full_name) != null:
			names.append(full_name)
	return names


static func live_schemas_by_name() -> Dictionary:
	var by_name := {}
	for schema in MCPTestFixtures.all_tool_schemas():
		by_name[str(schema.get("name", ""))] = schema
	return by_name


## Dispatches every read-only tool in the category and checks that each one
## is registered and returns a result envelope. Returns the number dispatched.
static func dispatch_read_only(test: AutoworkTest, category: String) -> int:
	var live := live_schemas_by_name()
	var adapter = MCPTestAdapter.create()
	var dispatched := 0
	for full_name in read_only_names(category):
		test.assert_true(live.has(full_name), "Manifest tool missing from live catalog: " + full_name)
		if not live.has(full_name):
			continue
		var args := MCPTestFixtures.minimal_args_from_schema(live[full_name] as Dictionary)
		var result = adapter.execute_tool_direct(full_name, args)
		test.assert_true(result is Dictionary, "Tool did not return a dictionary: " + full_name)
		if not (result is Dictionary):
			continue
		test.assert_true(result.has("ok") or result.has("error"), "Tool returned no result envelope: " + full_name)
		MCPTestFixtures.assert_tool_dispatched(test, result, full_name)
		dispatched += 1
	adapter.cleanup()
	return dispatched
