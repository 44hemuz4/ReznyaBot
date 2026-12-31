"""Midnight Ember shared design system for ReznyaBot."""

PALETTE = {
    "cyan": "#61C3B0", "ink": "#151E23", "pink": "#ED806D", "paper": "#EFF3F2"
}
THEMES = {
    "dark": {
        "background": "#151E23", "sidebar": "#1B282D", "surface": "#243237",
        "surface_alt": "#304147", "surface_input": "#18252A", "surface_hover": "#35484D",
        "border": "#35464C", "text": "#EFF3F2", "muted": "#B2C2C5",
        "primary": "#ED806D", "primary_hover": "#F39886", "primary_text": "#151E23",
        "accent": "#61C3B0", "accent_soft": "#344B4C", "video": "#11191D",
        "paper": "#EFF3F2", "scroll_track": "#18252A", "scroll_handle": "#4D6569",
        "selection": "#344B4C", "success": "#61C3B0", "danger": "#CB5D58",
    },
    "light": {
        "background": "#EFF3F2", "sidebar": "#E2EAE7", "surface": "#FFFFFF",
        "surface_alt": "#EAF0EE", "surface_input": "#F6F9F8", "surface_hover": "#DCE7E3",
        "border": "#C8D6D2", "text": "#151E23", "muted": "#4E6567",
        "primary": "#ED806D", "primary_hover": "#F39886", "primary_text": "#151E23",
        "accent": "#246D60", "accent_soft": "#D9EDE7", "video": "#11191D",
        "paper": "#EFF3F2", "scroll_track": "#E1E9E6", "scroll_handle": "#A0B7B0",
        "selection": "#BFE2D9", "success": "#246D60", "danger": "#B94C49",
    },
}


def stylesheet_for_theme(theme: str = "dark") -> str:
    """Return the complete application stylesheet for the selected theme."""
    t = THEMES.get(theme, THEMES["dark"])
    return f"""
QWidget {{
    color: {t['text']};
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 14px;
}}
QLabel, QCheckBox, QRadioButton, QGroupBox {{ background-color: transparent; }}
QMainWindow, QWidget#CentralRoot {{ background: {t['background']}; }}
QFrame#Sidebar {{ background: {t['sidebar']}; border: 0; border-radius: 14px; }}
QFrame#Header {{ background: {t['background']}; border-bottom: 1px solid {t['border']}; }}
QFrame#Panel, QFrame#MetricCard {{
    background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px;
}}
QFrame#VideoSurface {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#PanelSoft {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QLabel#PanelHint {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 10px; }}
QLabel#AppTitle {{ font-size: 22px; font-weight: 800; color: {t['primary']}; }}
QLabel#PageTitle {{ font-size: 26px; font-weight: 750; color: {t['text']}; }}
QLabel#Subtitle {{ color: {t['muted']}; font-size: 14px; }}
QLabel#MetricValue {{ font-size: 25px; font-weight: 750; color: {t['text']}; }}
QLabel#MetricCaption {{ color: {t['muted']}; font-size: 13px; }}
QLabel#SectionTitle {{ font-size: 17px; font-weight: 700; color: {t['text']}; }}
QLabel#Muted {{ color: {t['muted']}; font-size: 14px; }}
QLabel#HeaderTitle {{ font-size: 16px; font-weight: 700; color: {t['text']}; }}
QLabel#LocalBadge {{ color: {t['success']}; font-size: 13px; font-weight: 700; }}
QLabel#BrandCredit {{ color: {t['muted']}; font-size: 12px; font-weight: 600; }}
QLabel#BrandMark {{ background: transparent; border: none; }}
QLabel#BrandGroup {{ color: {t['muted']}; letter-spacing: 1px; font-size: 11px; padding-left: 8px; font-weight: 700; }}
QLabel#IntroTitle {{ font-size: 22px; font-weight: 750; color: {t['text']}; }}
QLabel#SideNoteTitle {{ font-weight: 750; color: {t['primary']}; }}
QPushButton {{
    background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 9px;
    padding: 10px 15px; color: {t['text']}; font-size: 14px; font-weight: 650;
}}
QPushButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QPushButton:pressed {{ background: {t['surface_input']}; }}
QPushButton:disabled {{ color: {t['muted']}; background: {t['surface_alt']}; border-color: {t['border']}; }}
QPushButton#PrimaryButton {{ background: {t['primary']}; border: 1px solid {t['primary']}; color: {t['primary_text']}; font-weight: 800; }}
QPushButton#PrimaryButton:hover {{ background: {t['primary_hover']}; }}
QPushButton#SuccessButton {{ background: #23834C; color: white; border: 1px solid #23834C; }}
QPushButton#SuccessButton:hover {{ background: #196C3C; }}
QPushButton#WarningButton {{ background: #E4BB80; color: #151E23; border: 1px solid #E4BB80; }}
QPushButton#WarningButton:hover {{ background: #F4CC65; }}
QPushButton#DangerButton {{ background: {t['danger']}; color: white; border: 1px solid {t['danger']}; }}
QPushButton#ThemeToggle {{ background: {t['surface_alt']}; border-color: {t['primary']}; font-weight: 700; }}
QPushButton#DangerButton:hover {{ background: {t['danger']}; }}
QPushButton#PrimaryButton:disabled, QPushButton#SuccessButton:disabled, QPushButton#WarningButton:disabled, QPushButton#DangerButton:disabled {{ background: {t['surface_alt']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#LikeButton {{ background: {t['accent_soft']}; border-color: {t['accent']}; color: {t['accent']}; font-size: 16px; }}
QPushButton#DislikeButton {{ background: {t['surface_alt']}; border-color: {t['border']}; color: {t['text']}; font-size: 16px; }}
QPushButton#NavButton {{ text-align: left; padding: 12px 14px; border: 1px solid transparent; background: transparent; color: {t['muted']}; font-weight: 650; font-size: 14px; }}
QPushButton#NavButton:hover {{ background: {t['surface_alt']}; color: {t['text']}; }}
QPushButton#NavButton[active="true"] {{ background: {t['accent_soft']}; border: 1px solid transparent; color: {t['accent']}; }}
QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit, QTableWidget {{
    background: {t['surface_input']}; color: {t['text']}; border: 1px solid {t['border']};
    border-radius: 8px; padding: 9px 11px; font-size: 14px; selection-background-color: {t['selection']};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {t['primary']}; }}
QComboBox::drop-down {{ border: 0; width: 28px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; selection-background-color: {t['selection']}; }}
QTableWidget {{ gridline-color: {t['border']}; padding: 4px; }}
QHeaderView::section {{ background: {t['surface_alt']}; color: {t['muted']}; border: 0; border-bottom: 1px solid {t['border']}; padding: 10px; font-weight: 700; font-size: 13px; }}
QTableWidget::item {{ padding: 8px; border-bottom: 1px solid {t['border']}; }}
QScrollBar:vertical {{ background: {t['scroll_track']}; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['scroll_handle']}; border-radius: 5px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QProgressBar {{ background: {t['surface_alt']}; border: 0; border-radius: 5px; height: 9px; text-align: center; }}
QProgressBar::chunk {{ background: {t['primary']}; border-radius: 5px; }}
QStatusBar {{ background: {t['surface']}; color: {t['muted']}; border-top: 1px solid {t['border']}; font-size: 13px; }}
QToolTip {{ background: {t['surface_alt']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; font-size: 13px; }}
QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; font-size: 14px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t['surface_hover']}; color: {t['text']}; }}
QFormLayout QLabel {{ font-size: 14px; }}
QCheckBox, QRadioButton {{ font-size: 14px; spacing: 8px; }}

/* Immersive short-video feed */
QWidget#ClipsFeedPage {{ background: {t['background']}; }}
QLabel#FeedPageTitle {{ color: {t['text']}; font-size: 29px; font-weight: 800; }}
QFrame#FeedTitleUnderline {{ background: {t['accent']}; border-radius: 2px; }}
QLabel#FeedCounter {{ color: {t['text']}; font-size: 17px; font-weight: 700; }}
QLabel#FeedHint {{ color: {t['muted']}; font-size: 16px; }}
QWidget#FeedInfoPanel {{ background: transparent; }}
QLabel#FeedEyebrow {{ color: {t['primary']}; font-size: 14px; font-weight: 800; letter-spacing: 1px; }}
QLabel#FeedClipTitle {{ color: {t['text']}; font-size: 27px; font-weight: 750; }}
QLabel#FeedClipMeta {{ color: {t['muted']}; font-size: 17px; }}
QLabel#FeedClipScore {{ color: {t['text']}; font-size: 16px; font-weight: 650; }}
QLabel#FeedRatingStatus {{ color: {t['accent']}; font-size: 16px; }}
QFrame#FeedStage {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 18px; }}
QVideoWidget#FeedVideoSurface {{ background: {t['video']}; border: 0; border-radius: 18px; }}
QSlider#FeedTimeline {{ background: transparent; min-height: 18px; max-height: 18px; }}
QSlider#FeedTimeline::groove:horizontal {{ height: 5px; background: {t['border']}; border-radius: 1px; }}
QSlider#FeedTimeline::sub-page:horizontal {{ background: {t['primary']}; border-radius: 1px; }}
QSlider#FeedTimeline::handle:horizontal {{ width: 16px; height: 16px; margin: -5px 0; background: {t['paper']}; border: 1px solid {t['primary']}; border-radius: 8px; }}
QWidget#FeedActionRail {{ background: transparent; }}
QLabel#FeedAvatar {{ color: white; background: {t['accent']}; border: 2px solid {t['paper']}; border-radius: 31px; font-size: 21px; font-weight: 800; }}
QToolButton#FeedLikeButton, QToolButton#FeedDislikeButton, QToolButton#FeedDownloadButton {{
    color: {t['text']}; background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 38px; font-size: 34px; font-weight: 750;
}}
QToolButton#FeedLikeButton:hover {{ background: {t['accent_soft']}; border-color: {t['accent']}; }}
QToolButton#FeedDislikeButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QToolButton#FeedDownloadButton:hover {{ background: {t['surface_hover']}; border-color: {t['primary']}; }}
QToolButton#FeedLikeButton[active="true"] {{ color: {t['accent']}; background: {t['accent_soft']}; border: 2px solid {t['accent']}; }}
QToolButton#FeedDislikeButton[active="true"] {{ color: {t['primary']}; background: {t['surface_hover']}; border: 2px solid {t['primary']}; }}
QLabel#FeedActionCaption {{ color: {t['muted']}; font-size: 16px; font-weight: 700; }}
QFrame#FeedEmptyState {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 20px; }}
QLabel#FeedEmptyIcon {{ color: {t['primary']}; font-size: 42px; font-weight: 850; }}
QLabel#FeedEmptyTitle {{ color: {t['text']}; font-size: 22px; font-weight: 750; }}
"""


# Backward-compatible alias used by older tests/tools.
APP_STYLE = stylesheet_for_theme("dark")
