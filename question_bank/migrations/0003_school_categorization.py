from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('national', '0001_initial'),
        ('question_bank', '0002_bankquestion_image_alter_bankquestion_module'),
    ]

    operations = [
        migrations.AddField(
            model_name='curriculumbook',
            name='school',
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='curriculum_books',
                to='national.school', verbose_name='مدرسه'),
        ),
        migrations.AlterField(
            model_name='curriculumbook',
            name='field',
            field=models.CharField(
                choices=[('network_software', 'شبکه و نرم\u200cافزار'),
                         ('computer', 'کامپیوتر'), ('electrical', 'برق'),
                         ('mechanical', 'مکانیک'), ('accounting', 'حسابداری'),
                         ('math', 'ریاضی'), ('experimental', 'تجربی'),
                         ('humanities', 'انسانی')],
                default='network_software', max_length=30, verbose_name='رشته'),
        ),
        migrations.AlterField(
            model_name='curriculumbook',
            name='title',
            field=models.CharField(max_length=200, verbose_name='نام درس'),
        ),
        migrations.AlterModelOptions(
            name='curriculumbook',
            options={'ordering': ['school', 'grade', 'title'],
                     'verbose_name': 'درس', 'verbose_name_plural': 'درس\u200cها'},
        ),
    ]