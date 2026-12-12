extends AutoworkTest

const MCPCategoryRunner = preload("res://tests/mcp_category_runner.gd")


func test_asset_tags_manifest_is_populated() -> void:
	var names := MCPCategoryRunner.manifest_names("asset_tags_tools")
	assert_gte(names.size(), 17, "asset_tags_tools should expose at least 17 tools")


func test_asset_tags_read_only_tools_dispatch() -> void:
	var dispatched := MCPCategoryRunner.dispatch_read_only(self, "asset_tags_tools")
	assert_gte(dispatched, 3, "Expected several read-only asset tag tools to dispatch")
