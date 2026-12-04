"""cerrar la base por fuera de la plataforma

Ivan (03/12/2026): «estamos ya con data delicada… necesitamos mucho refuerzo
en lo que es la seguridad». La revisión encontró que Supabase, además de la
conexión que usa el servidor, publica las tablas del esquema `public` en su
API de datos (`https://<proyecto>.supabase.co/rest/v1/...`). Esa API entra con
los roles `anon` y `authenticated`, y los dos tenían permiso total (leer,
escribir y borrar) en las 77 tablas, sin seguridad por fila: con la clave
pública del proyecto, cualquiera podía leer Clientes VIP o los usuarios, y
hasta cambiarlos, sin pasar por la plataforma.

La plataforma nunca usa esa API: el servidor entra con su propio usuario
(dueño de las tablas, que no se ve afectado por la seguridad por fila). Esta
migración:

1. Prende la seguridad por fila (RLS) en todas las tablas de `public`, sin
   reglas: para `anon` y `authenticated` no hay ninguna fila visible.
2. Si existen esos roles (en Supabase sí; en el Postgres de las pruebas no),
   les saca todos los permisos sobre tablas, secuencias y funciones, también
   para las tablas que se creen después.

Revision ID: 0102
Revises: 0101
Create Date: 2026-12-03
"""
from alembic import op

revision = "0102"
down_revision = "0101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;

          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
             AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
            REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon, authenticated;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # A propósito no vuelve a abrir nada: devolverle los permisos a `anon`
    # sería volver a publicar los datos. Solo apaga la seguridad por fila.
    op.execute(
        """
        DO $$
        DECLARE t record;
        BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', t.tablename);
          END LOOP;
        END $$;
        """
    )
