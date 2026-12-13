extends AutoworkTest
const MCPTestAdapter = preload("res://tests/mcp_test_adapter.gd")

func test_editor_tools():
	const MCPTestFixtures = preload("res://tests/mcp_test_fixtures.gd")
	if MCPTestFixtures.is_reduced_headless_catalog():
		pending("Editor tools require the editor (headless -s exposes a reduced set)")
		return
	var root_node = Node2D.new()
	root_node.name = "EditorRoot"
	add_child(root_node)
	autoqfree(root_node)
	
	var executor = MCPTestAdapter.create()
	executor.setup_sync()
	executor.set_test_scene_root(root_node)
	
	var tests = [
		{"tool": "editor_clear_output", "params": {}},
		{"tool": "editor_screenshot_game", "params": {"path": "res://test_screenshot.png"}},
		{"tool": "editor_open_scene", "params": {"path": "res://tests/fixtures/bench/world2d.tscn"}},
		{"tool": "editor_scene_is_loaded", "params": {"path": "res://tests/fixtures/bench/world2d.tscn"}}
	]
	
	for t in tests:
		if t.tool == "editor_open_scene":
			executor.set_test_scene_root(null)
		var res = executor.execute_tool(t.tool, t.params)
		assert_true(res.has("ok") or res.has("error"), "Tool failed entirely: " + t.tool)
		if t.tool == "editor_scene_is_loaded" and bool(res.get("ok", false)):
			if bool(res.get("loaded", false)):
				assert_eq(str(res.get("scene_path", "")), "res://tests/fixtures/bench/world2d.tscn")
			else:
				assert_true(res.has("loaded"), "editor_scene_is_loaded should return loaded field")
		
	# Cleanup
	var dir = DirAccess.open("res://")
	if dir and dir.file_exists("test_screenshot.png"):
		dir.remove("test_screenshot.png")
	
	executor.set_test_scene_root(null)
