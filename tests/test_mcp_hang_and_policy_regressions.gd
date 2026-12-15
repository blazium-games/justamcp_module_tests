extends AutoworkTest

const MCPTestAdapter = preload("res://tests/mcp_test_adapter.gd")
const MCPTestFixtures = preload("res://tests/mcp_test_fixtures.gd")

func test_call_toolset_and_execute_tool_enforce_readonly_policy() -> void:
	if MCPTestFixtures.is_reduced_headless_catalog():
		pending("Full JustAMCP tool catalog requires the editor")
		return
	var adapter = MCPTestAdapter.create()
	var opened = adapter.execute_tool_direct("blazium_session_open", {"name": "MetaPolicyAgent"})
	var session_id := str(opened.get("session_id", ""))
	assert_false(session_id.is_empty(), JSON.stringify(opened))

	# Read-only session must be blocked from mutating through execute_tool
	var exec_denied = adapter.execute_tool_direct("blazium_execute_tool", {
		"tool_name": "blazium_agent_probe_increment",
		"arguments": {},
		"_session_id": session_id,
	})
	assert_true(JSON.stringify(exec_denied).findn("read-only") >= 0, "execute_tool should enforce read-only policy: " + JSON.stringify(exec_denied))

	# Read-only session must be blocked from mutating through call_toolset
	var toolset_denied = adapter.execute_tool_direct("blazium_call_toolset", {
		"toolset": "project",
		"tool_name": "blazium_agent_probe_increment",
		"arguments": {},
		"_session_id": session_id,
	})
	assert_true(JSON.stringify(toolset_denied).findn("read-only") >= 0, "call_toolset should enforce read-only policy: " + JSON.stringify(toolset_denied))

	# Read-only session MUST be allowed to run expanded read-only discovery tools
	for ro_tool in ["blazium_get_project_info", "blazium_list_files", "blazium_get_autoloads", "blazium_get_project_settings"]:
		var res = adapter.execute_tool_direct(ro_tool, {"_session_id": session_id})
		assert_true(JSON.stringify(res).findn("read-only") < 0, ro_tool + " should be allowed on read-only session: " + JSON.stringify(res))

	adapter.cleanup()

func test_instance_bearer_is_128bit_hex_and_validates() -> void:
	var bearer := str(JustAMCPToolExecutor.instance_bearer())
	assert_gte(bearer.length(), 32, "instance_bearer should be at least 128-bit hex (32 chars), got: " + str(bearer.length()))
	assert_false(JustAMCPToolExecutor.bearer_authorizes(""))
	assert_false(JustAMCPToolExecutor.bearer_authorizes("Bearer invalid_token"))
	assert_true(JustAMCPToolExecutor.bearer_authorizes("Bearer " + bearer))

func test_low_processor_usage_mode_restored() -> void:
	var initial_low_proc := OS.low_processor_usage_mode
	OS.low_processor_usage_mode = true
	var adapter = MCPTestAdapter.create()
	var res = adapter.execute_tool_direct("blazium_get_project_info", {})
	assert_true(res is Dictionary, "Tool execution under low_processor_usage_mode should succeed")
	adapter.cleanup()
	OS.low_processor_usage_mode = initial_low_proc
