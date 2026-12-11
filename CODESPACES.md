# Usar o sistema no navegador (GitHub Codespaces)

O sistema roda num computador do GitHub e abre numa aba do navegador. Você não
precisa instalar nada. A conta pessoal do GitHub tem uma cota gratuita de horas
por mês, e o Codespace desliga sozinho depois de 30 minutos sem uso.

## 1. Abrir

1. Entre em https://github.com/natanfreitasjp-prog/gestao-compras
2. Clique no botão verde **Code**, na aba **Codespaces**, e depois em **Create codespace on main**.
3. Espere. Na primeira vez leva uns 5 a 10 minutos. Quando estiver pronto, a tela do
   sistema abre sozinha numa nova aba. Se não abrir, clique na aba **PORTS**, na
   parte de baixo, e no ícone de globo da linha **Sistema de Compras (5173)**.

Nas próximas vezes, entre em https://github.com/codespaces e clique no Codespace que já existe.
Ele volta com os dados que você deixou.

## 2. Criar o coordenador (só na primeira vez)

1. Na parte de baixo da tela, ao lado de **TERMINAL**, clique no **+** para abrir um terminal novo.
2. Digite, trocando pelo seu e-mail, e aperte Enter:

   ```
   ./criar-coordenador seu.email@empresa.com.br
   ```

3. Na aba do sistema, digite o mesmo e-mail e entre.

## Base de TESTES (separada da real)

O Codespace sobe dois sistemas:

- **Sistema real**: a aba da porta **5173**. Só entra o que vocês cadastrarem de verdade.
- **Base de testes**: a aba da porta **5174** (em **PORTAS**, linha "Base de TESTES", ícone do globo).
  Tem uma **faixa vermelha** no topo e banco próprio. Nada dela aparece no sistema real, nem nos
  indicadores e relatórios.

Entre nas duas com o mesmo e-mail do coordenador. Para encher a base de testes com dados fictícios
(compradores João, Maria e Carlos, fornecedores, obras, pedidos, tarefas, contratos e metas, todos
com o nome **EXEMPLO**), abra um terminal novo (+) e rode:

```
./carregar-dados-teste
```

Para apagar tudo da base de testes e deixá-la vazia (a base real não muda):

```
./apagar-dados-teste
```

## 3. Colocar as chaves do Sankhya (sandbox)

As chaves ficam guardadas no próprio GitHub, criptografadas. Elas nunca vão para o
código nem para o chat.

1. Entre em https://github.com/settings/codespaces e, em **Codespaces secrets**,
   clique em **New secret**.
2. Crie os três segredos abaixo, um de cada vez. Em **Repository access**, escolha `gestao-compras`.
   - `SANKHYA_CLIENT_ID`
   - `SANKHYA_CLIENT_SECRET`
   - `SANKHYA_X_TOKEN`
3. Volte ao Codespace. Vai aparecer um aviso para recarregar. Se não aparecer,
   feche a aba e abra o Codespace de novo pelo https://github.com/codespaces.
4. No sistema, abra **Integração Sankhya** e clique em **Testar conexão agora**.

## Se algo der errado

- Apareceu "O sistema ainda não foi instalado": rode `bash .devcontainer/iniciar.sh`
  e espere aparecer o endereço do sistema.
- Apareceu um aviso de "recovery mode": o ambiente não foi montado. Em https://github.com/codespaces, clique nos **três pontinhos**
  do Codespace, em **Delete**, e crie um novo pelo botão **Code**.

- A tela não abre: confira se o terminal onde o sistema subiu está aberto e mostra
  "Sistema de Compras: https://...". Se não, digite `bash .devcontainer/iniciar.sh`.
- Os registros técnicos ficam em `/tmp/compras/` (api.log, worker.log, beat.log).
