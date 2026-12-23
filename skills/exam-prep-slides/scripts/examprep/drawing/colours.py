"""Colours: conversion, brightness, and an ink that stays readable on a given ground."""

from reportlab.lib.colors import Color, HexColor, black


def col(c):
    """Colour from '#RRGGBB', a ReportLab colour, or None (black)."""
    if c is None:
        return black
    return c if isinstance(c, Color) else HexColor(c)


def hexstr(c):
    """'#RRGGBB' from a ReportLab colour or such a string; None is black."""
    if c is None:
        return '#000000'
    if isinstance(c, str):
        return c
    return '#%02X%02X%02X' % tuple(round(v * 255) for v in (c.red, c.green, c.blue))


def luminance(c):
    """Relative luminance of a colour, from 0 (black) to 1 (white), as WCAG defines it."""
    c = col(c)
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.red, c.green, c.blue)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def readable(ink, ground, ratio=3):
    """ink, or black or white if ink is hard to read on ground (contrast under ratio:1; small print needs 4.5)."""
    a, b = sorted((luminance(ink), luminance(ground)))
    if (b + 0.05) / (a + 0.05) >= ratio:
        return ink
    return '#000000' if luminance(ground) > 0.18 else '#FFFFFF'
