from django.core.files.storage import Storage


class DisabledUploadStorage(Storage):
    """Never save private uploads on Render's temporary filesystem."""
    def _save(self, name, content):
        raise ValueError('File uploads are unavailable until private storage is connected. Paste the reply text instead.')

    def exists(self, name):
        return False

    def _open(self, name, mode='rb'):
        raise FileNotFoundError('Private file storage is not connected')
