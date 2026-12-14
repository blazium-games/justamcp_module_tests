extends AutoworkTest

const MCPCategoryRunner = preload("res://tests/mcp_category_runner.gd")


func test_ergonomics_manifest_is_populated() -> void:
	var names := MCPCategoryRunner.manifest_names("ergonomics_tools")
	assert_gte(names.size(), 17, "ergonomics_tools should expose at least 17 tools")
	assert_true(names.has("blazium_node_find"), "node_find should be in the ergonomics manifest")


func test_ergonomics_read_only_tools_dispatch() -> void:
	var dispatched := MCPCategoryRunner.dispatch_read_only(self, "ergonomics_tools")
	assert_gte(dispatched, 4, "Expected several read-only ergonomics tools to dispatch")


func test_ergonomics_mutating_tools_are_not_swept() -> void:
	var read_only := MCPCategoryRunner.read_only_names("ergonomics_tools")
	assert_false(read_only.has("blazium_scene_reload"), "scene_reload must not run in the read-only sweep")
	assert_false(read_only.has("blazium_scene_extract"), "scene_extract must not run in the read-only sweep")
	assert_false(read_only.has("blazium_file_send"), "file_send must not run in the read-only sweep")
	assert_false(read_only.has("blazium_ui_build"), "ui_build must not run in the read-only sweep")
