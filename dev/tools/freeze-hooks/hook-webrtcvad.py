# The installed provider is webrtcvad-wheels, which exports webrtcvad.
from PyInstaller.utils.hooks import copy_metadata

datas = copy_metadata('webrtcvad-wheels')
hiddenimports = ['_webrtcvad']
