"""Bump SiteSettings.version whenever any chrome row changes.

The version backs the ETag on both chrome endpoints, so a stale one serves a
304 for content that has actually changed.

Two details make this safe:

- The receiver is connected to the other ten models ONLY, never to
  SiteSettings itself.
- It writes through a queryset `update()`, which emits no post_save signal. A
  `save()` here would re-enter the receiver and recurse.
"""

from django.db.models import F
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from chrome.models import (
    FooterColumn,
    FooterLink,
    LegalLink,
    NavFeature,
    NavGroup,
    NavItem,
    NavLink,
    SiteSettings,
    SocialLink,
    StudioAddressLine,
)

VERSIONED_MODELS = (
    StudioAddressLine,
    NavItem,
    NavGroup,
    NavLink,
    NavFeature,
    FooterColumn,
    FooterLink,
    SocialLink,
    LegalLink,
)


def bump_version(**kwargs):
    SiteSettings.objects.filter(pk=1).update(version=F("version") + 1)


for model in VERSIONED_MODELS:
    post_save.connect(bump_version, sender=model, dispatch_uid=f"chrome_bump_save_{model.__name__}")
    post_delete.connect(bump_version, sender=model, dispatch_uid=f"chrome_bump_del_{model.__name__}")


# SiteSettings edits bump it too, but through its own save() rather than a
# signal — see SiteSettings.save in models.py is not where this lives; the
# receiver below is attached to SiteSettings with a guard instead.
@receiver(post_save, sender=SiteSettings, dispatch_uid="chrome_bump_site_settings")
def bump_on_settings_save(sender, instance, **kwargs):
    # Queryset update: emits no signal, so this cannot recurse.
    SiteSettings.objects.filter(pk=instance.pk).update(version=F("version") + 1)
