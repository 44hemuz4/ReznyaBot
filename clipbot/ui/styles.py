"""Midnight Glass shared design system for ReznyaBot."""

from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"

PALETTE = {"midnight":"#23407A","text":"#F6F9FF","primary":"#DFEBFC","field":"#162C50"}
THEMES = {
    "dark": {
        "background": "#23407A", "sidebar": "#203C75", "surface": "#294779",
        "surface_alt": "rgba(198,220,255,32)", "surface_input": "#162C50", "surface_hover": "rgba(198,220,255,64)",
        "border": "rgba(205,225,255,82)", "text": "#F6F9FF", "muted": "#CFDEF2",
        "primary": "#DFEBFC", "primary_hover": "#F0F6FF", "primary_text": "#142440",
        "accent": "#91BAF8", "accent_soft": "#344B6C", "video": "#080D1C",
        "paper": "#DFEBFC", "scroll_track": "rgba(12,25,48,35)", "scroll_handle": "#7390BB",
        "selection": "#344B6C", "success": "#86D9B6", "danger": "#B94C49", "popup":"#20385C",
    },
    "light": {
        "background": "#CBD9EB", "sidebar": "#CBD9EB", "surface": "#E8F0FA",
        "surface_alt": "rgba(255,255,255,80)", "surface_input": "#DFE8F4", "surface_hover": "rgba(255,255,255,160)",
        "border": "rgba(49,79,119,70)", "text": "#182D49", "muted": "#4B617D",
        "primary": "#234A83", "primary_hover": "#315D9C", "primary_text": "#FFFFFF",
        "accent": "#3167A6", "accent_soft": "#C9DCF3", "video": "#080D1C",
        "paper": "#FFFFFF", "scroll_track": "rgba(75,97,125,24)", "scroll_handle": "#8CA5C6",
        "selection": "#C9DCF3", "success": "#216F57", "danger": "#B94C49", "popup":"#E8F0FA",
    },
}


def stylesheet_for_theme(theme: str = "dark") -> str:
    """Return the complete application stylesheet for the selected theme."""
    theme = theme if theme in THEMES else "dark"
    t = THEMES[theme]
    down = (ASSETS / f"glass-down-{theme}.png").as_posix()
    up = (ASSETS / f"glass-up-{theme}.png").as_posix()
    check = (ASSETS / f"glass-check-{theme}.png").as_posix()
    radio = (ASSETS / f"glass-radio-{theme}.png").as_posix()
    return f"""
QWidget {{
    color: {t['text']};
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 14px;
}}
QLabel, QCheckBox, QRadioButton, QGroupBox {{ background-color: transparent; }}
QMainWindow, QDialog {{ background: {t['background']}; }}
QWidget#CentralRoot, QStackedWidget, QScrollArea, QScrollArea > QWidget#qt_scrollarea_viewport, QScrollArea > QWidget#qt_scrollarea_viewport > QWidget {{ background: transparent; border: 0; }}
QFrame#Sidebar {{ background: transparent; border: 0; }}
QFrame#Header {{ background: transparent; border: 0; }}
QFrame#Panel, QFrame#MetricCard {{
    background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 28px;
}}
GlassPanel#Panel, GlassPanel#MetricCard, GlassPanel#FeedEmptyState {{ background: transparent; border: 0; }}
QFrame#VideoSurface {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#PanelSoft {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QLabel#PanelHint {{ background: transparent; border: 0; padding: 4px; color: {t['muted']}; }}
QLabel#AppTitle {{ font-size: 18px; font-weight: 500; color: {t['text']}; }}
QLabel#PageTitle {{ font-size: 26px; font-weight: 500; color: {t['text']}; }}
QLabel#Subtitle {{ color: {t['muted']}; font-size: 14px; }}
QLabel#MetricValue {{ font-size: 25px; font-weight: 500; color: {t['text']}; }}
QLabel#MetricCaption {{ color: {t['muted']}; font-size: 13px; }}
QLabel#SectionTitle {{ font-size: 17px; font-weight: 500; color: {t['text']}; }}
QLabel#Muted {{ color: {t['muted']}; font-size: 14px; }}
QLabel#HeaderTitle {{ font-size: 16px; font-weight: 500; color: {t['text']}; }}
QLabel#LocalBadge {{ color: {t['success']}; font-size: 13px; font-weight: 500; }}
QLabel#BrandCredit {{ color: {t['muted']}; font-size: 12px; font-weight: 600; }}
QLabel#BrandMark {{ background: transparent; border: none; }}
QLabel#BrandGroup {{ color: {t['muted']}; letter-spacing: 1px; font-size: 11px; padding-left: 8px; font-weight: 500; }}
QLabel#IntroTitle {{ font-size: 22px; font-weight: 500; color: {t['text']}; }}
QLabel#SideNoteTitle {{ font-weight: 500; color: {t['primary']}; }}
QPushButton {{
    background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 14px;
    padding: 10px 15px; color: {t['text']}; font-size: 14px; font-weight: 400;
}}
QPushButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QPushButton:pressed {{ background: {t['surface_input']}; }}
QPushButton:disabled {{ color: {t['muted']}; background: {t['surface_alt']}; border-color: {t['border']}; }}
QPushButton#PrimaryButton {{ background: {t['primary']}; border: 1px solid {t['primary']}; color: {t['primary_text']}; font-weight: 500; }}
QPushButton#PrimaryButton:hover {{ background: {t['primary_hover']}; }}
QPushButton:focus {{ border-color: {t['accent']}; }}
QPushButton#SuccessButton {{ background: #23834C; color: white; border: 1px solid #23834C; }}
QPushButton#SuccessButton:hover {{ background: #196C3C; }}
QPushButton#WarningButton {{ background: #E4BB80; color: #151E23; border: 1px solid #E4BB80; }}
QPushButton#WarningButton:hover {{ background: #F4CC65; }}
QPushButton#DangerButton {{ background: {t['danger']}; color: white; border: 1px solid {t['danger']}; }}
QPushButton#ThemeToggle {{ background: {t['surface_alt']}; border-color: {t['border']}; font-weight: 400; }}
QPushButton#DangerButton:hover {{ background: {t['danger']}; }}
QPushButton#PrimaryButton:disabled, QPushButton#SuccessButton:disabled, QPushButton#WarningButton:disabled, QPushButton#DangerButton:disabled {{ background: {t['surface_alt']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#LikeButton {{ background: {t['accent_soft']}; border-color: {t['accent']}; color: {t['accent']}; font-size: 16px; }}
QPushButton#DislikeButton {{ background: {t['surface_alt']}; border-color: {t['border']}; color: {t['text']}; font-size: 16px; }}
QPushButton#NavButton {{ padding: 8px 11px; border: 0; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; color: {t['muted']}; font-weight: 400; font-size: 14px; }}
QPushButton#NavButton:hover {{ background: {t['surface_alt']}; color: {t['text']}; }}
QPushButton#NavButton[active="true"] {{ background: transparent; border-bottom: 2px solid {t['text']}; color: {t['text']}; }}
QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit, QTableWidget {{
    background: {t['surface_input']}; color: {t['text']}; border: 1px solid {t['border']};
    border-radius: 12px; padding: 9px 11px; font-size: 14px; selection-background-color: {t['selection']};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {t['primary']}; }}
QComboBox {{ padding-right: 35px; }}
QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: center right; border: 0; width: 32px; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 12px; height: 8px; }}
QSpinBox {{ padding-right: 35px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 30px; border: 0; background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 12px; height: 8px; }}
QSpinBox::down-arrow {{ image: url("{down}"); width: 12px; height: 8px; }}
QComboBox QAbstractItemView {{ background: {t['popup']}; color: {t['text']}; border: 1px solid {t['border']}; selection-background-color: {t['selection']}; }}
QTableWidget {{ alternate-background-color: {t['popup']}; gridline-color: {t['border']}; padding: 4px; }}
QHeaderView::section {{ background: {t['popup']}; color: {t['muted']}; border: 0; border-bottom: 1px solid {t['border']}; padding: 10px; font-weight: 500; font-size: 13px; }}
QTableWidget::item {{ padding: 8px; border-bottom: 1px solid {t['border']}; }}
QScrollBar:vertical {{ background: {t['scroll_track']}; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['scroll_handle']}; border-radius: 5px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QProgressBar {{ background: {t['surface_alt']}; border: 0; border-radius: 5px; height: 9px; text-align: center; }}
QProgressBar::chunk {{ background: {t['primary']}; border-radius: 5px; }}
QStatusBar {{ background: {t['surface_input']}; color: {t['muted']}; border-top: 1px solid {t['border']}; font-size: 13px; }}
QToolTip {{ background: {t['popup']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; font-size: 13px; }}
QMenu {{ background: {t['popup']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; font-size: 14px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t['surface_hover']}; color: {t['text']}; }}
QFormLayout QLabel {{ font-size: 14px; }}
QCheckBox, QRadioButton {{ font-size: 14px; spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 18px; height: 18px; border: 1px solid {t['muted']}; background: {t['surface_alt']}; }}
QCheckBox::indicator {{ border-radius: 5px; }}
QRadioButton::indicator {{ border-radius: 10px; }}
QCheckBox::indicator:checked {{ image: url("{check}"); background: {t['accent_soft']}; }}
QRadioButton::indicator:checked {{ image: url("{radio}"); background: {t['accent_soft']}; }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ border-color: {t['border']}; }}

/* Immersive short-video feed */
QWidget#ClipsFeedPage {{ background: transparent; }}
QLabel#FeedPageTitle {{ color: {t['text']}; font-size: 29px; font-weight: 500; }}
QFrame#FeedTitleUnderline {{ background: {t['accent']}; border-radius: 2px; }}
QLabel#FeedCounter {{ color: {t['text']}; font-size: 17px; font-weight: 500; }}
QLabel#FeedHint {{ color: {t['muted']}; font-size: 16px; }}
QWidget#FeedInfoPanel {{ background: transparent; }}
QLabel#FeedEyebrow {{ color: {t['primary']}; font-size: 14px; font-weight: 500; letter-spacing: 1px; }}
QLabel#FeedClipTitle {{ color: {t['text']}; font-size: 27px; font-weight: 500; }}
QLabel#FeedClipMeta {{ color: {t['muted']}; font-size: 17px; }}
QLabel#FeedClipScore {{ color: {t['text']}; font-size: 16px; font-weight: 400; }}
QLabel#FeedRatingStatus {{ color: {t['accent']}; font-size: 16px; }}
QFrame#FeedStage {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 18px; }}
QVideoWidget#FeedVideoSurface {{ background: {t['video']}; border: 0; border-radius: 18px; }}
QSlider#FeedTimeline {{ background: transparent; min-height: 18px; max-height: 18px; }}
QSlider#FeedTimeline::groove:horizontal {{ height: 5px; background: {t['border']}; border-radius: 1px; }}
QSlider#FeedTimeline::sub-page:horizontal {{ background: {t['primary']}; border-radius: 1px; }}
QSlider#FeedTimeline::handle:horizontal {{ width: 16px; height: 16px; margin: -5px 0; background: {t['paper']}; border: 1px solid {t['primary']}; border-radius: 12px; }}
QWidget#FeedActionRail {{ background: transparent; }}
QLabel#FeedAvatar {{ color: white; background: {t['accent']}; border: 2px solid {t['paper']}; border-radius: 31px; font-size: 21px; font-weight: 500; }}
QToolButton#FeedLikeButton, QToolButton#FeedDislikeButton, QToolButton#FeedDownloadButton {{
    color: {t['text']}; background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 38px; font-size: 34px; font-weight: 500;
}}
QToolButton#FeedLikeButton:hover {{ background: {t['accent_soft']}; border-color: {t['accent']}; }}
QToolButton#FeedDislikeButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QToolButton#FeedDownloadButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QToolButton#FeedLikeButton[active="true"] {{ color: {t['accent']}; background: {t['accent_soft']}; border: 2px solid {t['accent']}; }}
QToolButton#FeedDislikeButton[active="true"] {{ color: {t['primary']}; background: {t['surface_hover']}; border: 2px solid {t['primary']}; }}
QLabel#FeedActionCaption {{ color: {t['muted']}; font-size: 16px; font-weight: 500; }}
QFrame#FeedEmptyState {{ background: transparent; border: 0; border-radius: 28px; }}
QLabel#FeedEmptyIcon {{ color: {t['primary']}; font-size: 42px; font-weight: 500; }}
QLabel#FeedEmptyTitle {{ color: {t['text']}; font-size: 22px; font-weight: 500; }}
"""


# Backward-compatible alias used by older tests/tools.
APP_STYLE = stylesheet_for_theme("dark")
