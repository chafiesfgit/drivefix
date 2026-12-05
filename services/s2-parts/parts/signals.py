"""Any write that can change what the catalogue shows empties the catalogue cache (after the commit)."""
from django.db import transaction
from django.db.models.signals import post_delete, post_save

from .cache import invalidate_catalogue
from .models import Offer, Part, Review


def _changed(sender, **kwargs):
    invalidate_catalogue()  # at once, so the writer never reads an old answer
    transaction.on_commit(invalidate_catalogue)  # and again after the commit, in case a reader cached the old rows meanwhile


for model in (Part, Offer, Review):
    post_save.connect(_changed, sender=model, dispatch_uid=f"catalogue-save-{model.__name__}")
    post_delete.connect(_changed, sender=model, dispatch_uid=f"catalogue-delete-{model.__name__}")
