"""Constants of the FamilyOS integration."""

from datetime import timedelta
from logging import Logger, getLogger

DOMAIN = "familyos"
LOGGER: Logger = getLogger(__package__)

CONF_ACT_FOR = "act_for"

# How often FamilyOS is asked. Asking is cheap (its change log says what to read again), and an automation that calls
# `homeassistant.update_entity` can ask more often.
SCAN_INTERVAL = timedelta(seconds=60)

# How far ahead the calendar entity looks for "the next event".
EVENT_WINDOW = timedelta(days=60)

# The features of a family this integration can use. A feature is available when FamilyOS has the
# extension switched on and the app's role may read it.
FEATURE_CALENDAR = "calendar"
FEATURE_SHOPPING = "shopping"
FEATURE_TASKS = "tasks"
FEATURE_CHORES = "chores"
FEATURE_BOARD = "board"
FEATURE_DRAFTS = "drafts"
