"""Unit conversions."""

from .constants import KG_PER_LB, METERS_PER_MILE


def lb_to_kg(pounds: float) -> float:
    """Convert pounds to kilograms."""
    return pounds * KG_PER_LB


def meters_to_miles(meters: float) -> float:
    """Convert metres to statute miles."""
    return meters / METERS_PER_MILE


def miles_to_meters(miles: float) -> float:
    """Convert statute miles to metres."""
    return miles * METERS_PER_MILE
