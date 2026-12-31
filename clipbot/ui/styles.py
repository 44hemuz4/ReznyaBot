"""Mono Glass shared design system for ReznyaBot."""

from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"

PALETTE = {'midnight': '#141414', 'text': '#F5F5F5', 'primary': '#2563EB', 'field': '#191919'}
THEMES = {'dark': {'background': '#141414',
          'sidebar': '#202020',
          'surface': '#262626',
          'surface_alt': '#303030',
          'surface_input': '#191919',
          'surface_hover': '#414141',
          'border': '#626262',
          'text': '#F5F5F5',
          'muted': '#BABABA',
          'primary': '#2563EB',
          'primary_hover': '#1D4ED8',
          'primary_text': '#FFFFFF',
          'accent': '#BDBDBD',
          'accent_soft': '#414141',
          'video': '#080808',
          'paper': '#F5F5F5',
          'scroll_track': '#191919',
          'scroll_handle': '#777777',
          'selection': '#414141',
          'success': '#E5E5E5',
          'danger': '#B91C1C',
          'popup': '#292929'},
 'light': {'background': '#ECECEC',
           'sidebar': '#ECECEC',
           'surface': '#F6F6F6',
           'surface_alt': '#FFFFFF',
           'surface_input': '#EDEDED',
           'surface_hover': '#E4E4E4',
           'border': '#CDCDCD',
           'text': '#1A1A1A',
           'muted': '#585858',
           'primary': '#2563EB',
           'primary_hover': '#1D4ED8',
           'primary_text': '#FFFFFF',
           'accent': '#626262',
           'accent_soft': '#D5D5D5',
           'video': '#080808',
           'paper': '#FFFFFF',
           'scroll_track': '#E4E4E4',
           'scroll_handle': '#999999',
           'selection': '#D5D5D5',
           'success': '#303030',
           'danger': '#B91C1C',
           'popup': '#F9F9F9'}}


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
QWidget#CentralRoot {{ background: {t['background']}; border: 0; }}
QStackedWidget, QScrollArea, QScrollArea > QWidget#qt_scrollarea_viewport, QScrollArea > QWidget#qt_scrollarea_viewport > QWidget {{ background: {t['background']}; border: 0; }}
QFrame#Sidebar {{ background: transparent; border: 0; }}
QFrame#Header {{ background: transparent; border: 0; }}
QFrame#Panel, QFrame#MetricCard, GlassPanel#Panel, GlassPanel#MetricCard, GlassPanel#FeedEmptyState {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {t['surface_alt']}, stop:1 {t['surface']});
    border: 1px solid {t['border']}; border-top-color: {t['accent']}; border-radius: 28px;
}}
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
QLabel#SideNoteTitle {{ font-weight: 500; color: {t['accent']}; }}
QPushButton {{
    background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 14px;
    padding: 10px 15px; color: {t['text']}; font-size: 14px; font-weight: 400;
}}
QPushButton:hover {{ background: {t['surface_hover']}; border-color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['surface_input']}; }}
QPushButton:disabled {{ color: {t['muted']}; background: {t['surface_alt']}; border-color: {t['border']}; }}
QPushButton#PrimaryButton {{ background: {t['primary']}; border: 1px solid {t['primary']}; color: {t['primary_text']}; font-weight: 500; }}
QPushButton#PrimaryButton:hover {{ background: {t['primary_hover']}; }}
QPushButton:focus {{ border-color: {t['accent']}; }}
QPushButton#SuccessButton {{ background: #23834C; color: white; border: 1px solid #23834C; }}
QPushButton#SuccessButton:hover {{ background: #196C3C; }}
QPushButton#WarningButton {{ background: #D97706; color: #FFFFFF; border: 1px solid #D97706; }}
QPushButton#WarningButton:hover {{ background: #B45309; }}
QPushButton#DangerButton {{ background: {t['danger']}; color: white; border: 1px solid {t['danger']}; }}
QPushButton#ThemeToggle {{ background: {t['surface_alt']}; border-color: {t['border']}; font-weight: 400; }}
QPushButton#DangerButton:hover {{ background: #991B1B; }}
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
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {t['accent']}; }}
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
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 5px; }}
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
QLabel#FeedEyebrow {{ color: {t['accent']}; font-size: 14px; font-weight: 500; letter-spacing: 1px; }}
QLabel#FeedClipTitle {{ color: {t['text']}; font-size: 27px; font-weight: 500; }}
QLabel#FeedClipMeta {{ color: {t['muted']}; font-size: 17px; }}
QLabel#FeedClipScore {{ color: {t['text']}; font-size: 16px; font-weight: 400; }}
QLabel#FeedRatingStatus {{ color: {t['accent']}; font-size: 16px; }}
QFrame#FeedStage {{ background: {t['video']}; border: 1px solid {t['border']}; border-radius: 18px; }}
QVideoWidget#FeedVideoSurface {{ background: {t['video']}; border: 0; border-radius: 18px; }}
QSlider#FeedTimeline {{ background: transparent; min-height: 18px; max-height: 18px; }}
QSlider#FeedTimeline::groove:horizontal {{ height: 5px; background: {t['border']}; border-radius: 1px; }}
QSlider#FeedTimeline::sub-page:horizontal {{ background: {t['accent']}; border-radius: 1px; }}
QSlider#FeedTimeline::handle:horizontal {{ width: 16px; height: 16px; margin: -5px 0; background: {t['paper']}; border: 1px solid {t['accent']}; border-radius: 12px; }}
QWidget#FeedActionRail {{ background: transparent; }}
QLabel#FeedAvatar {{ color: {t['text']}; background: {t['surface_alt']}; border: 2px solid {t['paper']}; border-radius: 31px; font-size: 21px; font-weight: 500; }}
QToolButton#FeedLikeButton, QToolButton#FeedDislikeButton, QToolButton#FeedDownloadButton {{
    color: {t['text']}; background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 38px; font-size: 34px; font-weight: 500;
}}
QToolButton#FeedLikeButton:hover {{ background: {t['accent_soft']}; border-color: {t['accent']}; }}
QToolButton#FeedDislikeButton:hover {{ background: {t['surface_hover']}; border-color: {t['accent']}; }}
QToolButton#FeedDownloadButton:hover {{ background: {t['primary']}; border-color: {t['primary']}; color: white; }}
QToolButton#FeedLikeButton[active="true"] {{ color: {t['accent']}; background: {t['accent_soft']}; border: 2px solid {t['accent']}; }}
QToolButton#FeedDislikeButton[active="true"] {{ color: {t['accent']}; background: {t['surface_hover']}; border: 2px solid {t['accent']}; }}
QLabel#FeedActionCaption {{ color: {t['muted']}; font-size: 16px; font-weight: 500; }}
QFrame#FeedEmptyState {{ background: {t['surface_alt']}; border: 1px solid {t['border']}; border-radius: 28px; }}
QLabel#FeedEmptyIcon {{ color: {t['accent']}; font-size: 42px; font-weight: 500; }}
QLabel#FeedEmptyTitle {{ color: {t['text']}; font-size: 22px; font-weight: 500; }}
"""


# Backward-compatible alias used by older tests/tools.
APP_STYLE = stylesheet_for_theme("dark")
