# random tests and stuff (mostly ignore)

from http_frames import SettingsFrame, HeadersFrame

settingsFrame = SettingsFrame(
{
    "SETTINGS_MAX_CONCURRENT_STREAMS": bytes.fromhex("00000064"),
    "SETTINGS_INITIAL_WINDOW_SIZE": bytes.fromhex("0000ffff")
})

print(settingsFrame.to_bytes())

headersFrame = HeadersFrame({
    ':method': 'GET',
    ':path': '/test/',
    'X-Some-Header': 'some_value'
})

print(headersFrame.to_bytes())
