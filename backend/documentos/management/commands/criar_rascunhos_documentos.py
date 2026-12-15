"""
Cadastra como RASCUNHO os textos sugeridos em documentos/rascunhos/*.md.

Os textos NÃO têm revisão jurídica: servem de ponto de partida para o dono
revisar no painel ("Documentos e termos"). Trazem pontos marcados com
"[A CONFIRMAR", e o sistema não deixa publicar enquanto houver marca.

Só cria o rascunho de um tipo que ainda não tem nenhuma versão (nem
rascunho, nem publicada). Nunca altera nem substitui o que já existe.

    python manage.py criar_rascunhos_documentos
"""

from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from documentos.models import Documento
from reservas.regras import POLITICA_V1, POLITICA_V2

PASTA = Path(__file__).resolve().parents[2] / "rascunhos"


def ler_rascunho(caminho):
    """Separa o título (primeira linha "# ...") do restante do texto."""
    linhas = caminho.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    titulo = ""
    if linhas and linhas[0].startswith("# "):
        titulo = linhas.pop(0)[2:].strip()
    return titulo, "\n".join(linhas).strip() + "\n"


class Command(BaseCommand):
    help = "Cadastra como rascunho os textos sugeridos dos documentos (só tipos sem nenhuma versão)."

    def handle(self, *args, **opcoes):
        criados = 0
        for tipo, nome in Documento.TIPOS:
            caminho = PASTA / f"{tipo}.md"
            if not caminho.exists():
                self.stdout.write(f"- {nome}: sem texto sugerido, nada feito.")
                continue

            with transaction.atomic():
                if Documento.objects.select_for_update().filter(tipo=tipo).exists():
                    self.stdout.write(f"- {nome}: já existe versão, nada feito.")
                    continue
                titulo, conteudo = ler_rascunho(caminho)
                doc = Documento.objects.create(
                    tipo=tipo,
                    versao=Documento.proxima_versao(tipo),
                    titulo=titulo or nome,
                    conteudo=conteudo,
                    # O texto sugerido do Regulamento descreve a regra v2.
                    politica_cancelamento=(
                        POLITICA_V2 if tipo == Documento.REGULAMENTO else POLITICA_V1
                    ),
                )
            criados += 1
            self.stdout.write(self.style.SUCCESS(
                f"- {nome}: rascunho criado ({doc.pontos_a_confirmar()} ponto(s) a confirmar)."
            ))

        self.stdout.write(
            f"{criados} rascunho(s) criado(s). Revise no painel, em \"Documentos e termos\". "
            "Os textos não têm revisão jurídica."
        )
