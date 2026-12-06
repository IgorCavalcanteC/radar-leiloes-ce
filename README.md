# Radar de Leilões CE

Agregador de leilões de imóveis do Ceará. Um robô (GitHub Actions, executado num PC da Apex) coleta as fontes a cada 4 h, calcula desconto e margem sobre o mercado, criptografa tudo com a sua senha e publica no GitHub Pages.

## Fontes
| Fonte | Como coleta | Situação |
|---|---|---|
| Portal Zuk (CE) | Leitor próprio: praças, lance, ocupação, pagamento, débitos | ativo |
| Mega Leilões (CE) | Leitor próprio: praças, lance, avaliação, ocupação, comitente | ativo |
| Leiloeiros locais (Francisco Freitas, Maria Fixer) | Listagem por JavaScript — precisa de leitor | pendente |
| Caixa (CE) | CSV oficial + detalhe — bloqueado no GitHub (CAPTCHA) | desativado |
| Outros sites | Robô genérico (`config/fontes.yaml`), IA ou regex + PDF do edital | sob demanda |

Diagnóstico de um site novo: **Actions → Sondar sites → Run workflow** com as URLs.

## Configuração (uma vez)
1. **Settings → Secrets and variables → Actions → New repository secret**
   - `SENHA_SITE`: senha de acesso ao site (obrigatório)
   - `ANTHROPIC_API_KEY`: opcional; melhora muito a leitura de sites de leiloeiros e editais
2. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, pasta `/docs`
3. **Actions → Coleta de leilões → Run workflow** para a primeira coleta

## Coletor no PC da Apex (opcional — só para reativar a Caixa)
A Caixa bloqueia os servidores do GitHub (CAPTCHA Radware), então a coleta roda num computador do escritório que fica ligado.

1. No PC (Windows): instalar **Git for Windows** e **Python 3.12** (marcar "Add python.exe to PATH").
2. No GitHub: **Settings → Actions → Runners → New self-hosted runner → Windows**. Abrir o PowerShell **como administrador** e rodar os comandos que a página mostra, um a um, dentro de `C:\actions-runner`.
3. No `config.cmd`: nome do runner = `apex-radar`; quando pedir *labels* adicionais, digitar `radar`; em *run as service*, responder **Y**.
4. Configurar o Windows para **não suspender** (Energia → Suspender: Nunca).
5. Segurança (repo público): **Settings → Actions → General → Fork pull request workflows from outside collaborators → Require approval for all outside collaborators**. Nunca aprovar execução de PR de terceiros.

Se o PC estiver desligado, a coleta fica na fila e roda quando ele voltar (até 24 h).

## Manutenção
- **Novo leiloeiro**: adicionar bloco em `config/fontes.yaml` com a URL da listagem.
- **Valor de mercado**: preencher `config/mercado.csv` (`cidade;bairro;tipo;rs_m2;fonte;data`). Sem linha para o bairro/cidade, a margem não é calculada.
- **Trocar a senha**: alterar o secret e rodar o workflow.
- Testes: `pip install -r requirements.txt pytest && python -m pytest -q`

## Limites conhecidos
- Se alguma fonte bloquear ou sair do ar, a rodada mantém os dados anteriores e marca a fonte como "falhou".
- Ocupação e débitos vêm do texto publicado; sempre confira o edital antes de dar lance.
