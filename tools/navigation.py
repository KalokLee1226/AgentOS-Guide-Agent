from robot import create_robot


robot = create_robot()


def navigate_to(poi_id: str) -> dict:
    """导航机器人到指定展品。"""

    if not isinstance(poi_id, str) or not poi_id.strip():
        return {
            "success": False,
            "error_code": "INVALID_POI",
            "error": "无效的导航目标"
        }

    return robot.navigate_to(poi_id.strip())


def get_navigation_status() -> dict:
    """获取机器人当前导航状态。"""

    return robot.get_status()


def cancel_navigation() -> dict:
    """取消当前导航任务。"""

    return robot.stop()
