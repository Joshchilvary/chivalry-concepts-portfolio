from django.core.files.storage import storages


def get_resume_storage():
    return storages["resume"]
