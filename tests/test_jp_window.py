from unittest.mock import Mock

import pytest

from touken import jp_listener, jp_window


@pytest.mark.parametrize('event', [None, {'method': 'Page.frameNavigated'}])
def test_window_rechecks_layout_after_idle_or_navigation(event):
    socket = Mock(backlog=[])
    socket.recv.return_value = event
    socket.call.side_effect = [{}, {'result': {'value': True}}, {'result': {'value': False}}]
    jp_window._watch_page(socket, 'layout')
    assert [c.args[0] for c in socket.call.call_args_list] == [
        'Page.enable', 'Runtime.evaluate', 'Runtime.evaluate']
    socket.recv.assert_called_once()


def test_reconnecting_existing_window_starts_one_watcher(monkeypatch):
    listener = Mock()
    monkeypatch.setattr(jp_listener, '_listener', listener)
    monkeypatch.setattr(jp_window, '_watcher', None)
    thread = Mock()
    monkeypatch.setattr(jp_window, 'threading', Mock(Thread=thread))
    jp_listener.start_listener(launch_browser_if_needed=True)
    jp_listener.start_listener(launch_browser_if_needed=True)
    thread.return_value.start.assert_called_once()
    thread.return_value.is_alive.return_value = False
    jp_window.follow_window()
    assert thread.return_value.start.call_count == 2
