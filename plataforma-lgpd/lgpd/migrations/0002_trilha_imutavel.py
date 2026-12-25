from django.db import migrations

SQLITE = [
    "CREATE TRIGGER trilha_sem_update BEFORE UPDATE ON lgpd_registroauditoria BEGIN SELECT RAISE(ABORT, 'trilha imutavel'); END",
    "CREATE TRIGGER trilha_sem_delete BEFORE DELETE ON lgpd_registroauditoria BEGIN SELECT RAISE(ABORT, 'trilha imutavel'); END",
]
POSTGRES = [
    "CREATE FUNCTION lgpd_trilha_imutavel() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'trilha imutavel'; END $$",
    "CREATE TRIGGER trilha_imutavel BEFORE UPDATE OR DELETE ON lgpd_registroauditoria "
    "FOR EACH ROW EXECUTE FUNCTION lgpd_trilha_imutavel()",
    "CREATE TRIGGER trilha_sem_truncate BEFORE TRUNCATE ON lgpd_registroauditoria "
    "FOR EACH STATEMENT EXECUTE FUNCTION lgpd_trilha_imutavel()",
]


def aplicar(apps, schema_editor):
    for sql in {"sqlite": SQLITE, "postgresql": POSTGRES}[schema_editor.connection.vendor]:
        schema_editor.execute(sql)
    apps.get_model("lgpd", "CabecaTrilha").objects.create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("lgpd", "0001_initial")]
    # Sem reversão: a trilha não deve voltar a ser editável por uma migração desfeita.
    operations = [migrations.RunPython(aplicar)]
