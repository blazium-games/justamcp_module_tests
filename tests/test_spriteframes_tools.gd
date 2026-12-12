extends AutoworkTest

const MCPCategoryRunner = preload("res://tests/mcp_category_runner.gd")
const MCPTestAdapter = preload("res://tests/mcp_test_adapter.gd")

const TMP_DIR := "res://tmp"
const SF_PATH := "res://tmp/autowork_spriteframes_lifecycle.tres"


func test_spriteframes_read_only_tools_dispatch() -> void:
	var dispatched := MCPCategoryRunner.dispatch_read_only(self, "spriteframes_tools")
	assert_gte(dispatched, 5, "Expected several read-only SpriteFrames tools to dispatch")


func test_spriteframes_animation_lifecycle_round_trip() -> void:
	DirAccess.make_dir_recursive_absolute(TMP_DIR)
	var abs_path := ProjectSettings.globalize_path(SF_PATH)
	if FileAccess.file_exists(SF_PATH):
		DirAccess.remove_absolute(abs_path)

	var adapter = MCPTestAdapter.create()

	var created = adapter.execute_tool_direct("blazium_spriteframes_create", {"path": SF_PATH, "keep_default": false})
	assert_true(created.get("ok", false), "spriteframes_create should succeed: " + str(created))
	assert_true(FileAccess.file_exists(SF_PATH), "spriteframes_create should write the resource")

	var added = adapter.execute_tool_direct("blazium_spriteframes_add_animation", {
		"path": SF_PATH, "animation": "walk", "fps": 8, "loop": true
	})
	assert_true(added.get("ok", false), "spriteframes_add_animation should succeed: " + str(added))

	var frames := ResourceLoader.load(SF_PATH, "", ResourceLoader.CACHE_MODE_IGNORE) as SpriteFrames
	assert_not_null(frames, "Saved SpriteFrames should load")
	if frames != null:
		assert_true(frames.has_animation("walk"), "walk should exist after add_animation")
		assert_eq(frames.get_animation_speed("walk"), 8.0, "fps should be applied")
		assert_true(frames.get_animation_loop("walk"), "loop should be applied")

	var speed = adapter.execute_tool_direct("blazium_spriteframes_set_animation_speed", {
		"path": SF_PATH, "animation": "walk", "fps": 12
	})
	assert_true(speed.get("ok", false), "spriteframes_set_animation_speed should succeed: " + str(speed))

	var loop = adapter.execute_tool_direct("blazium_spriteframes_set_animation_loop", {
		"path": SF_PATH, "animation": "walk", "loop": false
	})
	assert_true(loop.get("ok", false), "spriteframes_set_animation_loop should succeed: " + str(loop))

	var renamed = adapter.execute_tool_direct("blazium_spriteframes_rename_animation", {
		"path": SF_PATH, "animation": "walk", "new_name": "run"
	})
	assert_true(renamed.get("ok", false), "spriteframes_rename_animation should succeed: " + str(renamed))

	var listed = adapter.execute_tool_direct("blazium_spriteframes_list_animations", {"path": SF_PATH})
	assert_true(listed.get("ok", false), "spriteframes_list_animations should succeed: " + str(listed))

	frames = ResourceLoader.load(SF_PATH, "", ResourceLoader.CACHE_MODE_IGNORE) as SpriteFrames
	if frames != null:
		assert_true(frames.has_animation("run"), "run should exist after rename")
		assert_false(frames.has_animation("walk"), "walk should be gone after rename")
		assert_eq(frames.get_animation_speed("run"), 12.0, "speed change should persist")
		assert_false(frames.get_animation_loop("run"), "loop change should persist")

	var removed = adapter.execute_tool_direct("blazium_spriteframes_remove_animation", {
		"path": SF_PATH, "animation": "run"
	})
	assert_true(removed.get("ok", false), "spriteframes_remove_animation should succeed: " + str(removed))

	frames = ResourceLoader.load(SF_PATH, "", ResourceLoader.CACHE_MODE_IGNORE) as SpriteFrames
	if frames != null:
		assert_false(frames.has_animation("run"), "run should be removed")

	adapter.cleanup()
	DirAccess.remove_absolute(abs_path)
