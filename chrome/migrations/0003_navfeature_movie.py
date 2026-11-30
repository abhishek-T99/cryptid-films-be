"""Link NavFeature to a Movie, and turn its display fields into overrides.

Hand-edited from the generated migration. `makemigrations` emitted
Remove + Add for the four renamed fields, which is correct for the schema and
WRONG for the data — it would silently drop whatever an editor had typed into
the featured card. RenameField preserves it: the authored values simply become
overrides, which is exactly what they now mean.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("assets", "0001_initial"),
        ("chrome", "0002_link_page_fks"),
        ("films", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="navfeature", old_name="eyebrow", new_name="eyebrow_override"
        ),
        migrations.RenameField(
            model_name="navfeature", old_name="title", new_name="title_override"
        ),
        migrations.RenameField(
            model_name="navfeature", old_name="meta", new_name="meta_override"
        ),
        migrations.RenameField(
            model_name="navfeature", old_name="image", new_name="image_override"
        ),
        # Each was required when it was the only source of the value. Now that
        # a linked Movie can supply it, each becomes optional.
        migrations.AlterField(
            model_name="navfeature",
            name="eyebrow_override",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AlterField(
            model_name="navfeature",
            name="title_override",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AlterField(
            model_name="navfeature",
            name="meta_override",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AlterField(
            model_name="navfeature",
            name="image_override",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="assets.asset",
            ),
        ),
        migrations.AddField(
            model_name="navfeature",
            name="movie",
            field=models.ForeignKey(
                blank=True,
                help_text=(
                    "Link a film and the card derives from it. "
                    "Any field filled in below still wins."
                ),
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="films.movie",
            ),
        ),
    ]
