"""Account for dock panels when fitting the existing toolbar to the screen."""
def reserved_dock_width(window):
    getter = getattr(window, "centralWidget", None)
    central = getter() if getter else None
    if central is None:
        return 0
    return max(0, window.width()-central.width())


def toolbar_width_budget(window, toolbar_width):
    screen = window.screen()
    if screen is None:
        return toolbar_width
    available = screen.availableGeometry().width() - reserved_dock_width(window) - 20
    return min(toolbar_width, max(0, available))
