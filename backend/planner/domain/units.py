"""Unit conversions, and the weight of the loaded truck."""

from .constants import KG_PER_LB, MAX_GROSS_LB, METERS_PER_MILE, TRUCK_TARE_LB


def gross_weight_lb(load_lb: float) -> float:
    """Return the weight of the truck with its cargo: cargo plus the empty truck, capped."""
    return min(load_lb + TRUCK_TARE_LB, MAX_GROSS_LB)


def lb_to_kg(pounds: float) -> float:
    return pounds * KG_PER_LB


def meters_to_miles(meters: float) -> float:
    return meters / METERS_PER_MILE


def miles_to_meters(miles: float) -> float:
    return miles * METERS_PER_MILE
