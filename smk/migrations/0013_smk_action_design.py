from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('smk', '0012_delegated_corrective_actions')]

    operations = [
        migrations.CreateModel(
            name='SmkActionDesign',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('display_order', models.PositiveIntegerField(default=0, verbose_name='Порядок отображения')),
                ('finding', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='action_designs',
                    to='smk.smknonconformity', verbose_name='Выявленное несоответствие',
                )),
                ('result', models.OneToOneField(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name='design', to='smk.smkcorrectiveaction',
                    verbose_name='Разработанное мероприятие',
                )),
            ],
            options={
                'ordering': ['display_order', 'pk'],
                'verbose_name': 'Поручение на разработку КМ',
                'verbose_name_plural': 'Поручения на разработку КМ',
            },
        ),
    ]
