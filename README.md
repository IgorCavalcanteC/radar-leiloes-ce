# Radar de Leilões CE

Agregador de leilões de imóveis do Ceará. Um robô no GitHub Actions coleta as fontes a cada 4 h, calcula desconto e margem sobre o mercado, criptografa tudo com a sua senha e publica no GitHub Pages.

## Fontes
| Fonte | Como coleta | Situação |
|---|---|---|
| Caixa (CE) | Lista oficial em CSV + página de detalhe (pagamento, ocupação, débitos, edital) | pronto |
| Leiloeiros JUCEC e judiciais (TJCE, TRF5, TRT7) | Robô genérico por site (`config/fontes.yaml`), extração por IA ou regex, lê o PDF do edital | incluir os sites |

## Configuração (uma vez)
1. **Settings → Secrets and variables → Actions → New repository secret**
   - `SENHA_SITE`: senha de acesso ao site (obrigatório)
   - `ANTHROPIC_API_KEY`: opcional; melhora muito a leitura de sites de leiloeiros e editais
2. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, pasta `/docs`
3. **Actions → Coleta de leilões → Run workflow** para a primeira coleta

## Manutenção
- **Novo leiloeiro**: adicionar bloco em `config/fontes.yaml` com a URL da listagem.
- **Valor de mercado**: preencher `config/mercado.csv` (`cidade;bairro;tipo;rs_m2;fonte;data`). Sem linha para o bairro/cidade, a margem não é calculada.
- **Trocar a senha**: alterar o secret e rodar o workflow.
- Testes: `pip install -r requirements.txt pytest && python -m pytest -q`

## Limites conhecidos
- O site da Caixa tem proteção anti-robô; se bloquear os servidores do GitHub, a rodada mantém os dados anteriores e marca a fonte como "falhou".
- Ocupação e débitos vêm do texto publicado; sempre confira o edital antes de dar lance.
