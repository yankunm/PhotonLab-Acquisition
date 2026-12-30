STYLES = {
    "go": ("#218653", "#196e44", "#ffffff", "#218653"),
    "stop": ("#fff1f1", "#ffe0e0", "#b93c3c", "#e4b4b4"),
    "abort": ("#c43c3c", "#a82e2e", "#ffffff", "#c43c3c"),
    "neutral": ("#edf2f8", "#e0eaf7", "#34465c", "#d6dee8"),
}


def style_button(button, role="neutral"):
    bg, hover, fg, border = STYLES[role]

    button.setStyleSheet(f"""
        QPushButton {{
            border-radius: 6px;
            padding: 6px 14px;
            font-size: 12px;
            font-weight: 600;
            min-height: 22px;
        }}
        QPushButton:enabled {{
            background: {bg};
            color: {fg};
            border: 1px solid {border};
        }}
        QPushButton:enabled:hover {{
            background: {hover};
        }}
        QPushButton:disabled {{
            background: #edf0f4;
            color: #a0a9b5;
            border: 1px solid #e1e6ec;
        }}
    """)
