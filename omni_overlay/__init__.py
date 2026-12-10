"""Omni-Overlay: review Anki cards in a small floating window over any app.

https://github.com/Bloomy-Yuki/omni-overlay — MIT License.
"""
from aqt import gui_hooks

from . import controller

gui_hooks.profile_did_open.append(controller.on_profile_open)
gui_hooks.profile_will_close.append(controller.on_profile_close)
gui_hooks.state_did_change.append(controller.on_state_change)
gui_hooks.reviewer_did_show_question.append(lambda card: controller.refresh())
gui_hooks.reviewer_did_show_answer.append(lambda card: controller.refresh())
