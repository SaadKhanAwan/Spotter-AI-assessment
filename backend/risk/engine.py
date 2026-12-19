"""
Risk engine — converts weather + load into a risk level.

This is the *scored* logic of the assessment, so it lives in one small,
dependency-free module that is trivially unit-testable. Nothing in here
touches Django, the database, or the network.

Design (easy to explain in a video/interview):

  Every checkpoint is scored on a 0–4 severity scale:

      0 = Low, 1 = Moderate, 2 = High, 3 = Severe, 4 = No Travel

  Three independent "hazard" scores are computed and the WORST one wins:
  a checkpoint is only as safe as its most dangerous hazard.

    1. Wind + load   — the rules given in the requirements (see below)
    2. Rain          — heavy rain reduces traction and visibility
    3. Snow          — the most dangerous for a heavy truck

Wind + load rules (exact, from the requirements):
    * Wind >= 55 mph                                -> No Travel  (always)
    * Wind 45–54 mph AND load > 30,000 lb           -> No Travel
    * Wind 35–44 mph AND load > 40,000 lb           -> Severe
    * Wind 45–54 mph (load <= 30,000 lb)            -> Severe     (sensible)
    * Wind 35–44 mph (load <= 40,000 lb)            -> High       (sensible)
    * Wind 25–34 mph                                -> Moderate   (sensible)
    * Wind <  25 mph                                -> Low        (sensible)

Rain thresholds (inches of liquid precipitation per hour):
    * >= 0.50 in/hr  -> Severe   (flash-flood / hydroplaning risk)
    * 0.30–0.50      -> High     (poor visibility, reduced traction)
    * 0.10–0.30      -> Moderate (noticeable rain, wet roads)
    * <  0.10        -> Low

Snow thresholds (inches of snowfall per hour):
    * >= 0.50 in/hr  -> No Travel (white-out / road-closure conditions)
    * 0.20–0.50      -> Severe    (rapid accumulation)
    * 0.05–0.20      -> High      (slick roads, reduced visibility)
    * 0.01–0.05      -> Moderate  (light snow)
    * <  0.01        -> Low
"""

# Risk level names, in order of severity. Keeping the order here means the
# recommendation logic later can compare them with simple indexing.
LOW = "Low"
MODERATE = "Moderate"
HIGH = "High"
SEVERE = "Severe"
NO_TRAVEL = "No Travel"

RISK_LEVELS = [LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL]

# Numeric severity, used to pick the "worst" hazard and to compute an
# average risk per route. Public so tests (and later code) can rely on it.
SEVERITY = {level: index for index, level in enumerate(RISK_LEVELS)}


def severity_of(level: str) -> int:
    """Return the numeric severity (0–4) for a risk level string."""
    return SEVERITY[level]


# --- Wind thresholds (mph) -------------------------------------------------

WIND_NO_TRAVEL = 55.0          # >= this is always No Travel
WIND_SEVERE = 45.0             # 45–54 window
WIND_HIGH = 35.0               # 35–44 window
WIND_MODERATE = 25.0           # 25–34 window

# Load thresholds (pounds)
WIND_NO_TRAVEL_LOAD = 30_000   # load above this turns 45–54 wind into No Travel
WIND_SEVERE_LOAD = 40_000      # load above this turns 35–44 wind into Severe

# --- Rain thresholds (inches of precipitation per hour) --------------------

RAIN_SEVERE = 0.50
RAIN_HIGH = 0.30
RAIN_MODERATE = 0.10

# --- Snow thresholds (inches of snowfall per hour) -------------------------

SNOW_NO_TRAVEL = 0.50
SNOW_SEVERE = 0.20
SNOW_HIGH = 0.05
SNOW_MODERATE = 0.01


def wind_risk(wind_mph: float, load_lbs: float) -> str:
    """Risk level from wind speed and load weight (the scored rules)."""
    if wind_mph >= WIND_NO_TRAVEL:
        return NO_TRAVEL
    if wind_mph >= WIND_SEVERE:
        # 45–54 mph. Heavy loads make it unsurvivable.
        return NO_TRAVEL if load_lbs > WIND_NO_TRAVEL_LOAD else SEVERE
    if wind_mph >= WIND_HIGH:
        # 35–44 mph. Very heavy loads escalate to Severe.
        return SEVERE if load_lbs > WIND_SEVERE_LOAD else HIGH
    if wind_mph >= WIND_MODERATE:
        return MODERATE
    return LOW


def rain_risk(rain_in_per_hr: float) -> str:
    """Risk level from rainfall rate (inches of liquid precipitation / hour)."""
    if rain_in_per_hr >= RAIN_SEVERE:
        return SEVERE
    if rain_in_per_hr >= RAIN_HIGH:
        return HIGH
    if rain_in_per_hr >= RAIN_MODERATE:
        return MODERATE
    return LOW


def snow_risk(snow_in_per_hr: float) -> str:
    """Risk level from snowfall rate (inches of snow / hour)."""
    if snow_in_per_hr >= SNOW_NO_TRAVEL:
        return NO_TRAVEL
    if snow_in_per_hr >= SNOW_SEVERE:
        return SEVERE
    if snow_in_per_hr >= SNOW_HIGH:
        return HIGH
    if snow_in_per_hr >= SNOW_MODERATE:
        return MODERATE
    return LOW


def risk_level(
    wind_mph: float,
    load_lbs: float,
    rain_in_per_hr: float = 0.0,
    snow_in_per_hr: float = 0.0,
) -> str:
    """
    Overall risk level for a checkpoint.

    The checkpoint is only as safe as its most dangerous hazard: take the
    worst (highest severity) of wind/load, rain, and snow.
    """
    hazards = [
        wind_risk(wind_mph, load_lbs),
        rain_risk(rain_in_per_hr),
        snow_risk(snow_in_per_hr),
    ]
    return max(hazards, key=severity_of)
