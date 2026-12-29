"""Theme styles for ReznyaBot, built from the Color Hunt palette."""

PALETTE = {
    "cyan": "#08D9D6",
    "ink": "#252A34",
    "pink": "#FF2E63",
    "paper": "#EAEAEA",
}

THEMES = {
    "dark": {
        "background": PALETTE["ink"],
        "surface": "#2D3440",
        "surface_alt": "#343C49",
        "surface_input": "#202630",
        "surface_hover": "#3B4552",
        "border": "#46515F",
        "text": PALETTE["paper"],
        "muted": "#B8C0CA",
        "primary": PALETTE["cyan"],
        "primary_hover": "#38E5E2",
        "primary_text": PALETTE["ink"],
        "accent": PALETTE["pink"],
        "accent_soft": "#512A3A",
        "video": "#11151B",
        "paper": PALETTE["paper"],
        "scroll_track": "#202630",
        "scroll_handle": "#566170",
        "selection": "#087F83",
        "success": "#65D6B0",
    },
    "light": {
        "background": PALETTE["paper"],
        "surface": "#FFFFFF",
        "surface_alt": "#F4F6F7",
        "surface_input": "#FFFFFF",
        "surface_hover": "#E0E7E9",
        "border": "#CBD4D8",
        "text": PALETTE["ink"],
        "muted": "#58636E",
        "primary": PALETTE["cyan"],
        "primary_hover": "#32E5E2",
        "primary_text": PALETTE["ink"],
        "accent": PALETTE["pink"],
        "accent_soft": "#FFE0E9",
        "video": "#11151B",
        "paper": PALETTE["paper"],
        "scroll_track": "#E0E5E7",
        "scroll_handle": "#AAB5BB",
        "selection": "#79D9D6",
        "success": "#147E65",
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
QFrame#Sidebar {{ background: {t['surface']}; border-right: 1px solid {t['border']}; }}
QFrame#Header {{ background: {t['surface']}; border-bottom: 1px solid {t['border']}; }}
QFrame#Panel, QFrame#MetricCard {{
    background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 14px;
}}
QFrame#VideoSurface {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#PanelSoft {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QLabel#PanelHint {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 10px; }}
QLabel#AppTitle {{ font-size: 22px; font-weight: 800; color: {t['text']}; }}
QLabel#PageTitle {{ font-size: 28px; font-weight: 750; color: {t['text']}; }}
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
QPushButton#WarningButton {{ background: #E9B949; color: #252A34; border: 1px solid #E9B949; }}
QPushButton#WarningButton:hover {{ background: #F4CC65; }}
QPushButton#DangerButton {{ background: #FF2E63; color: #252A34; border: 1px solid #FF2E63; }}
QPushButton#ThemeToggle {{ background: {t['surface_alt']}; border-color: {t['primary']}; font-weight: 700; }}
QPushButton#DangerButton:hover {{ background: #FF6289; }}
QPushButton#PrimaryButton:disabled, QPushButton#SuccessButton:disabled, QPushButton#WarningButton:disabled, QPushButton#DangerButton:disabled {{ background: {t['surface_alt']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#LikeButton {{ background: {t['accent_soft']}; border-color: {t['accent']}; color: {t['accent']}; font-size: 16px; }}
QPushButton#DislikeButton {{ background: {t['surface_alt']}; border-color: {t['border']}; color: {t['text']}; font-size: 16px; }}
QPushButton#NavButton {{ text-align: left; padding: 12px 14px; border: 1px solid transparent; background: transparent; color: {t['muted']}; font-weight: 650; font-size: 14px; }}
QPushButton#NavButton:hover {{ background: {t['surface_alt']}; color: {t['text']}; }}
QPushButton#NavButton[active="true"] {{ background: {t['accent_soft']}; border: 1px solid {t['accent']}; color: {t['accent']}; }}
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
