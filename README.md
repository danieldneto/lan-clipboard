# 📋 LAN Clipboard — Área de Transferência Web

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Depend%C3%AAncias-Zero-10B981?style=for-the-badge)
![Offline Ready](https://img.shields.io/badge/Rede%20Local-100%25%20Offline-6366F1?style=for-the-badge)

Uma **área de transferência web leve e instantânea** para compartilhar comandos, links, trechos de código e textos entre computadores e celulares conectados na **mesma rede local (Wi-Fi / LAN)** — sem precisar de nuvem, contas, aplicativos ou `pip install`.

---

## ✨ Funcionalidades

- ⚡ **Zero dependências externas** — usa apenas a biblioteca padrão do Python 3 e HTML/CSS/JS puro (funciona 100% offline na LAN).
- 🔄 **Sincronização automática (Auto-Sync)** — atualiza automaticamente quando outro dispositivo salva um novo texto, sem sobrescrever o que você estiver digitando.
- 🕘 **Histórico recente em memória** — mantém os últimos textos salvos com cópia ou restauração em um clique.
- 🌐 **Detecção automática do IP local** — exibe no terminal e na interface web o endereço exato (`http://192.168.x.x:8000`) para compartilhar com outros dispositivos.
- 🧵 **Servidor multi-thread e seguro** — usa `ThreadingHTTPServer` com proteção `thread-safe`, limite de tamanho de payload e sem expor arquivos locais do diretório.
- 📱 **Interface responsiva** — funciona bem no desktop e no celular, com atalho `Ctrl+Enter` / `Cmd+Enter` para salvar rapidamente.
- 🔌 **API HTTP simples** — compatível com `curl` e scripts de automação.

---

## 🚀 Como Iniciar

### Pré-requisitos

- **Python 3.9+** instalado na máquina que vai hospedar o servidor.
- Os demais dispositivos conectados na **mesma rede Wi-Fi ou cabo (LAN)**.

### Passo a passo

1. **Clone o repositório:**
   ```bash
   git clone https://github.com/danieldneto/lan-clipboard.git
   cd lan-clipboard
   ```

2. **Inicie o servidor:**
   ```bash
   python3 server.py
   ```

3. **Acesse pelo navegador:**
   Ao iniciar, o terminal exibirá os endereços prontos para uso:
   ```text
   ========================================================
     📋 Área de Transferência Web (LAN Clipboard)
   ========================================================
     • Acesso local : http://localhost:8000
     • Acesso rede  : http://192.168.1.15:8000
     • Limite texto : 5 MB | Histórico: 15 itens
     • Pressione Ctrl+C para encerrar
   ========================================================
   ```
   - No seu computador, abra `http://localhost:8000`.
   - Em outros PCs ou celulares da mesma rede, abra o link exibido em **Acesso rede** (ex.: `http://192.168.1.15:8000`).

---

## ⚙️ Opções de Linha de Comando

Você pode personalizar a execução do `server.py` com argumentos opcionais:

| Argumento | Padrão | Descrição |
| :--- | :--- | :--- |
| `-p`, `--port` | `8000` | Porta HTTP em que o servidor vai escutar (também aceita variável `PORT`). |
| `--host` | `0.0.0.0` | Endereço de bind (`0.0.0.0` libera para a rede local; `127.0.0.1` restringe à máquina). |
| `--max-size-mb` | `5` | Tamanho máximo permitido por texto salvo (em MB). |
| `--history` | `15` | Quantidade máxima de itens mantidos no histórico em memória. |
| `-q`, `--quiet` | `False` | Oculta os logs de requisições HTTP no terminal. |

**Exemplo rodando na porta `3000` com histórico de `30` itens:**
```bash
python3 server.py --port 3000 --history 30
```

---

## 🧠 Como Funciona

```mermaid
flowchart LR
    A["PC / Celular A (Navegador)"] -- "POST /api/clipboard" --> S["server.py (Memória RAM)"]
    S -- "GET /api/clipboard (Auto-Sync)" --> B["PC / Celular B (Navegador)"]
    S -- "GET /api/text" --> C["Terminal / curl"]
```

1. O `server.py` inicia um servidor HTTP multi-thread (`ThreadingHTTPServer`) que serve apenas a página `index.html` e os endpoints da API.
2. Todo o conteúdo fica **exclusivamente em memória RAM** (em uma estrutura `ClipboardStore` protegida por `threading.Lock`). Ao encerrar o servidor com `Ctrl+C`, nada fica gravado em disco.
3. Cada salvamento incrementa um contador de `version` e move o texto anterior para o histórico em memória.
4. Os navegadores abertos na rede fazem uma checagem leve periódica (`Auto-Sync`) para receber novidades automaticamente.

---

## 🔌 Endpoints da API

Você também pode integrar a área de transferência ao seu terminal ou scripts usando `curl`:

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/api/clipboard` | Retorna JSON com `text`, `version`, `updated_at`, `updated_by`, `length` e `history`. |
| `POST` | `/api/clipboard` | Salva um novo texto (`application/json` com `{"text": "..."}` ou `text/plain`). |
| `DELETE` | `/api/clipboard` | Limpa o texto atual (mantendo o anterior no histórico). |
| `GET` | `/api/text` | Retorna apenas o texto puro (`text/plain`). |
| `POST` | `/api/text` | Salva texto puro (`text/plain`) e retorna `OK`. |
| `GET` | `/api/info` | Retorna metadados do servidor (`lan_ip`, `port`, `lan_url`, `max_size`). |

### Exemplos com `curl`

```bash
# Enviar um texto para a área de transferência na rede
curl -X POST http://192.168.1.15:8000/api/text -d "docker compose up -d"

# Ler o texto atual diretamente no terminal
curl http://192.168.1.15:8000/api/text
```

---

## 📁 Estrutura do Projeto

```text
.
├── index.html   # Interface web responsiva (HTML + CSS + JS puro)
├── server.py    # Servidor HTTP multi-thread e API REST em Python
├── README.md    # Documentação do projeto
└── .gitignore   # Arquivos ignorados pelo Git
```

---

## 🔒 Privacidade e Segurança

- **Uso recomendado:** redes locais confiáveis (casa, escritório ou laboratório).
- **Sem persistência em disco:** ao fechar o servidor, o texto e o histórico são descartados da memória.
- **Arquivos protegidos:** o servidor entrega apenas o `index.html` e as rotas `/api/*`, não expondo o código-fonte nem outros arquivos da pasta.
- **Firewall:** se outros dispositivos não conseguirem acessar, verifique se a porta escolhida (padrão `8000`) está liberada no firewall do sistema operacional.
