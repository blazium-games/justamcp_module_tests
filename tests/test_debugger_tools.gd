extends AutoworkTest

const MCPCategoryRunner = preload("res://tests/mcp_category_runner.gd")


func test_debugger_manifest_is_populated() -> void:
	var names := MCPCategoryRunner.manifest_names("debugger_tools")
	assert_gte(names.size(), 18, "debugger_tools should expose at least 18 tools")
	assert_true(names.has("blazium_debug_status"), "debug_status should be in the debugger manifest")


func test_debugger_read_only_tools_dispatch() -> void:
	var dispatched := MCPCategoryRunner.dispatch_read_only(self, "debugger_tools")
	assert_gte(dispatched, 5, "Expected several read-only debugger tools to dispatch")


func test_debugger_read_only_names_exclude_mutating_verbs() -> void:
	for name in MCPCategoryRunner.read_only_names("debugger_tools"):
		assert_false(str(name).ends_with("_run"), "debug_run must not be dispatched by the read-only sweep")
		assert_false(str(name).ends_with("_stop"), "debug_stop must not be dispatched by the read-only sweep")
		assert_false(str(name).ends_with("_eval"), "debug_eval must not be dispatched by the read-only sweep")
