# Configuração do Google Cloud Console (OAuth2 Desktop para Google Tarefas)

Guia passo a passo para gerar o arquivo `credentials.json` usado pelo `GoogleTasksConnector` do **Remote Tasks Widget**, usando apenas o escopo oficial da **Google Tasks API** (`https://www.googleapis.com/auth/tasks`).

> **Segurança:** nunca faça commit de `credentials.json` nem de `token.json` no repositório. Ambos já estão no `.gitignore` e devem viver em `~/.config/phonebox-tasks/` com permissão `0600`.

---

## 1. Criar um projeto no Google Cloud Console

1. Acesse https://console.cloud.google.com/ e faça login com a conta Google onde estão suas tarefas.
2. No seletor de projetos no topo da página, clique em **Novo Projeto** (*New Project*).
3. Dê um nome fácil de identificar, por exemplo `phonebox-remote-tasks`.
4. Deixe o local padrão e clique em **Criar** (*Create*).
5. Certifique-se de que o projeto recém-criado está selecionado no topo.

---

## 2. Ativar a Google Tasks API

1. No menu lateral, vá em **APIs e serviços → Biblioteca** (*APIs & Services → Library*).
2. Pesquise por **Google Tasks API**.
3. Clique no card **Google Tasks API** e depois em **Ativar** (*Enable*).

---

## 3. Configurar a Tela de Consentimento OAuth (Google Auth Platform)

1. No menu lateral, vá em **APIs e serviços → Tela de permissão OAuth** (*OAuth consent screen*) — nas telas mais novas aparece como **Google Auth Platform → Branding / Audience**.
2. Em **Tipo de usuário** (*User type / Audience*), selecione **Externo** (*External*) e clique em **Criar** (*Create*).
3. Preencha os campos obrigatórios mínimos:
   - **Nome do app:** `PhoneBox Remote Tasks`
   - **E-mail de suporte:** seu próprio e-mail Google
   - **E-mail do desenvolvedor:** seu próprio e-mail Google
4. Clique em **Salvar e continuar**.
5. Em **Acesso a dados / Escopos** (*Scopes*): clique em **Adicionar ou remover escopos**, procure `https://www.googleapis.com/auth/tasks` (ler, criar, editar e concluir tarefas), marque e clique em **Atualizar → Salvar e continuar**.
6. Em **Usuários de teste** (*Test users*): adicione **o seu próprio e-mail Google** e salve.

> [!IMPORTANT]
> **Dica crucial para não perder o login toda semana (limite de 7 dias):**  
> Enquanto o app estiver em status **Em teste** (*Testing*), o Google revoga automaticamente o `refresh_token` a cada **7 dias**, forçando você a autenticar de novo.  
> Como o app é **estritamente pessoal** (só a sua conta Google vai acessá-lo), na aba **Público-alvo / Audience** (ou *OAuth consent screen*), clique em **Publicar app** (*Publish app*) → **Confirmar** para mudar o status para **Em produção** (*In production*).  
> Você **não** precisa passar pela verificação paga/formal do Google para usar o próprio app pessoal: ao fazer login na etapa 5, basta clicar em **Avançado → Acessar PhoneBox Remote Tasks (não seguro)**.

---

## 4. Criar a credencial OAuth2 Desktop (`credentials.json`)

1. No menu lateral, vá em **APIs e serviços → Credenciais** (*Credentials*) — ou **Google Auth Platform → Clients**.
2. Clique em **+ Criar credenciais → ID do cliente OAuth** (*Create credentials → OAuth client ID*).
3. Em **Tipo de aplicativo** (*Application type*), escolha **App para computador** (*Desktop app*).
4. Nome: `phonebox-tasks-linux`.
5. Clique em **Criar** (*Create*).
6. Na janela que abrir, clique em **Baixar JSON** (*Download JSON*).

---

## 5. Salvar com permissão segura no Linux

Mova o arquivo baixado para o diretório de configuração do projeto com permissão restrita apenas ao seu usuário (`0700` no diretório, `0600` no arquivo):

```bash
mkdir -p ~/.config/phonebox-tasks
chmod 700 ~/.config/phonebox-tasks
mv ~/Downloads/client_secret_*.json ~/.config/phonebox-tasks/credentials.json
chmod 600 ~/.config/phonebox-tasks/credentials.json
```

---

## 6. Autenticar pela primeira vez (gerar `token.json`)

Depois que o pacote `phonebox-tasks` estiver instalado (épico **E04 / Story 4.1**), execute:

```bash
phonebox-tasks auth google
```

1. O navegador será aberto automaticamente (fluxo loopback local via `google-auth-oauthlib`).
2. Escolha a sua conta Google.
3. Se aparecer o aviso *"O Google não verificou este app"*, clique em **Avançado → Acessar PhoneBox Remote Tasks (não seguro)**.
4. Conceda permissão para gerenciar suas tarefas.
5. O arquivo `~/.config/phonebox-tasks/token.json` será salvo com permissão `0600`.
6. Valide a configuração e o acesso às suas listas com:

```bash
phonebox-tasks doctor
```

---

## Solução rápida de problemas

- **`Error 403: access_denied`:** confira se o seu e-mail está listado em *Test users* (caso o app ainda esteja em *Testing*).
- **`invalid_grant` / `Token has been expired or revoked`:** acontece após 7 dias se o app ficou em *Testing*, ou se você trocou a senha/revogou o acesso. Publique o app para *In production* (etapa 3) e rode `phonebox-tasks auth google` novamente.
- **Nenhuma lista retornada além de `@default`:** confirme no `config.json` que `google.lists` está configurado como `["*"]` (padrão) para puxar todas as suas listas/categorias.
- **Permissão insegura no `doctor`:** rode `chmod 600 ~/.config/phonebox-tasks/credentials.json ~/.config/phonebox-tasks/token.json`.
