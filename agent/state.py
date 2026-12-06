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
        self.localized = None
        self.can_start = None
        self.pose = None
        self.distance_to_goal = None
        self.stop_confirmed = None

        self.guide_phase = None
        self.pending_speech_id = None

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

        if action in {"navigate_to", "cancel_navigation"}:
            self.guide_phase = None
            self.pending_speech_id = None

        for field in (
            "localized",
            "can_start",
            "pose",
            "distance_to_goal",
            "stop_confirmed"
        ):
            if field in result:
                setattr(self, field, result[field])

        if result.get("error_code") in {
            "COMMUNICATION_ERROR",
            "TASK_MISMATCH",
            "INVALID_START_RESPONSE",
            "START_UNCONFIRMED"
        }:
            self.navigation_status = "unknown"
            self.can_start = None
            self.localized = None
            self.pose = None
            self.distance_to_goal = None
            self.stop_confirmed = None
            return

        if result.get("error_code") in {
            "INVALID_POI",
            "MOTION_DISABLED",
            "NOT_READY"
        }:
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

            confirmed = (
                result.get("success") is True
                and nav_status == "stopped"
                and result.get("stop_confirmed") is True
            )

            self.status = "idle"

            if confirmed:
                self.navigation_status = "stopped"
                self.navigation_task_id = None
                self.target_poi = None
                self.distance_to_goal = None
                self.stop_confirmed = True
                self.can_start = result.get("can_start")

                if "current_poi" in result:
                    self.current_poi = result["current_poi"]
            else:
                self.navigation_status = "unknown"
                self.stop_confirmed = False
                self.can_start = None

    def get_guide_state(self):
        if self.navigation_status in {
            "moving", "navigating"
        }:
            return "navigating"

        if self.navigation_status in {
            "unknown", "blocked", "failed",
            "waiting_localization"
        }:
            return "attention_required"

        if self.status == "working":
            return "processing"

        if self.guide_phase:
            return self.guide_phase

        if self.current_poi:
            return "waiting"

        return "idle"

    def to_dict(self):
        return {
            "current_poi": self.current_poi,
            "target_poi": self.target_poi,
            "visited_pois": list(self.visited_pois),
            "status": self.status,
            "guide_state": self.get_guide_state(),
            "pending_speech_id": self.pending_speech_id,
            "navigation_status": self.navigation_status,
            "navigation_task_id": self.navigation_task_id,
            "localized": self.localized,
            "can_start": self.can_start,
            "pose": self.pose,
            "distance_to_goal": self.distance_to_goal,
            "stop_confirmed": self.stop_confirmed,
        }
