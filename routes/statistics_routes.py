"""Reusable statistics view function.

Main v4 already registers GET /statistics in routes/request_routes.py.
Do not register a second route for that URL.
"""
from flask import current_app, g, render_template, request
from coordinators.statistics_coordinator import StatisticsCoordinator


def render_statistics_page():
    """Render the existing statistics template using live JSON records.

    This helper is intended to be called by the existing protected
    workflow.statistics endpoint; it is NOT a standalone public route.
    """
    coordinator = StatisticsCoordinator(
        current_app.extensions["workflow"]["store"],
        current_app.config["CLOCK"],
    )
    report = coordinator.report(request.args, g.current_user)
    return render_template("statistics.html", **report)
