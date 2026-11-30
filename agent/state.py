class AgentState:
    def __init__(self):
        self.current_poi = None
        self.target_poi = None
        self.visited_pois = []

        # Agent execution state
        self.status = "idle"

        # Navigation execution state
        self.navigation_status = "idle"
        self.navigation_task_id = None

    def set_current_poi(self, poi_id: str):
        self.current_poi = poi_id

        if poi_id not in self.visited_pois:
            self.visited_pois.append(poi_id)

    def set_status(self, status: str):
        self.status = status

    def update_navigation(self, action: str, result: dict,
                          arguments: dict):

        if not isinstance(result, dict):
            return

        nav_status = result.get("status")

        if action == "navigate_to":
            self.target_poi = arguments.get("poi_id")

            self.navigation_task_id = result.get("task_id")

            self.navigation_status = (
                nav_status or "unknown"
            )

            if not result.get("success"):
                self.navigation_status = nav_status or "failed"
                return

            if nav_status == "arrived":
                poi = result.get("poi_id") or self.target_poi

                if poi:
                    self.set_current_poi(poi)

        elif action == "get_navigation_status":

            if not result.get("success"):
                return

            if nav_status:
                self.navigation_status = nav_status

            if "task_id" in result:
                self.navigation_task_id = result["task_id"]

            if "target_poi" in result:
                self.target_poi = result["target_poi"]

            if nav_status == "arrived":
                poi = (
                    result.get("current_poi")
                    or result.get("poi_id")
                )

                if poi:
                    self.set_current_poi(poi)

        elif action == "cancel_navigation":

            if result.get("success"):
                self.navigation_status = nav_status or "unknown"

    def to_dict(self):
        return {
            "current_poi": self.current_poi,
            "target_poi": self.target_poi,
            "visited_pois": list(self.visited_pois),
            "status": self.status,
            "navigation_status": self.navigation_status,
            "navigation_task_id": self.navigation_task_id,
        }
