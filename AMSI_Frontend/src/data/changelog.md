<!--
  Changelog da tela "Novidades & Atualizações" (ChangelogPage).

  Como editar:
    ## AAAA-MM-DD        -> um DEPLOY (data ISO). A ordem do arquivo é a da tela:
                            mais recente PRIMEIRO (o primeiro já abre expandido).
    ### Título do ponto  -> um PONTO (em geral, um commit) dentro do deploy.
    texto do detalhe     -> parágrafo do ponto, logo abaixo do título. Pode ocupar
                            uma ou várias linhas (são unidas por espaço). Linha em
                            branco separa os pontos.

  Qualquer coisa fora desse padrão (este comentário, por exemplo) é ignorada.
  Não precisa mexer em código para publicar um novo deploy: basta editar este arquivo.
-->

## 2026-12-17

### Depois do login, sempre o Dashboard
Todos os perfis agora caem direto no Dashboard ao entrar, inclusive logo depois de definir a senha pelo link do e-mail (antes só o Consulta ia para lá; os demais iam para a Home). Links com destino específico também deixam de desviar o login para outra tela.

## 2026-12-16

### Lista de lançamentos: ordenar pela coluna
A tabela agora mostra de forma clara como está ordenada: a coluna ativa tem uma seta (▲ crescente, ▼ decrescente) e uma frase acima da tabela diz "Ordenado por ...". A ordem padrão continua sendo Vencimento, do mais antigo para o mais novo. Para mudar, dê dois cliques no cabeçalho da coluna (ou Enter, se estiver usando o teclado); dois cliques de novo na coluna que já está ordenando inverte a ordem. A ordenação vale para todas as páginas da lista, não só a que está na tela, e todas as colunas (menos "Ações") podem ser usadas.

### Dashboard abre no mês passado
Ao entrar no painel, o mês selecionado agora é o mês passado (o mês atual ainda está em andamento). Para o perfil Consulta, o botão do meio ("mês anterior") é o que vem selecionado; o mês atual continua a um toque. A lista "Resultado" acompanha: mostra os lançamentos de Resultado do mês anterior ao selecionado.

### Consulta cai direto no dashboard ao definir a senha
Quem é do perfil Consulta e define a senha pelo link do e-mail agora vai direto para o dashboard, em vez da página inicial.

## 2026-11-19

### Dashboard: período com 3 botões para quem só consulta
Para o perfil Consulta, o filtro do painel virou "Período", com três botões: dois meses atrás, mês anterior e mês atual (ex.: "Setembro/26", "Outubro/26", "Novembro/26"). O mês atual já vem selecionado e, ao tocar em outro, os dados carregam na hora. No celular os nomes aparecem abreviados e o mês selecionado é mostrado por extenso ao lado de "Período". Administrador e Operador continuam com o campo de mês e o botão "Pesquisar".

### Dashboard: textos dos indicadores Receitas, Despesas e Resultado
Ao passar o mouse sobre os cards, o texto agora é direto: Receitas = "Total dos recebimentos", Despesas = "Total dos pagamentos" e Resultado = "Saldo em caixa". Ao clicar, a janela de detalhes traz esse mesmo texto como subtítulo, abaixo do título.

## 2026-11-17

### Novo status "Abonado"
A diretoria pode dispensar um lançamento do pagamento: no modal "Efetivar Lançamento" (só Administrador) há o novo botão "Abonar", que dá baixa e muda o status para "Abonado". Só lançamentos em aberto (vencidos ou não, nunca estornos) podem ser abonados, e o abono pode ser desfeito pelo histórico (volta para Aberto). Abonado tem filtro próprio na lista e NÃO é somado a nada: não entra em receita, despesa, a receber, a pagar nem inadimplência; abonar um lançamento vencido também tira o cliente/fornecedor da inadimplência. A planilha exportada ganhou as colunas "Abonado por" e "Data de Abono" (perfis Administrador e Operador).

### Dashboard: um mês por vez e novo card "Resultado"
O filtro do painel agora é um único campo de mês (sem mais "de/até"). O card "Saldo" foi substituído por "Resultado": Receitas menos Despesas do mês, somadas aos lançamentos de natureza "Resultado" do mês anterior. Esses lançamentos aparecem numa nova lista, "Resultado de <mês anterior>", logo abaixo das listas de Receitas e Despesas, para todos os perfis.

## 2026-11-12

### Lista de lançamentos agora é paginada
A lista de lançamentos passou a ser dividida em páginas de 50, com navegação numerada no rodapé e o total do conjunto filtrado no cabeçalho. As ações na linha (efetivar, aprovar, editar, excluir ou reverter) mantêm você na mesma página, em vez de voltar para a primeira.

### Tipos de conta "Resultado": registros que ficam fora do painel
Os tipos de conta agora podem ter a natureza "Resultado", além de Crédito e Débito. Lançamentos de um tipo "Resultado" aparecem normalmente na lista e na planilha, e o filtro de Natureza ganhou a opção "Resultado" — mas eles não entram em nenhum número do painel (receitas, despesas, saldo, a receber/pagar ou inadimplência). Como são neutros, não têm reembolso: ao lançar por um tipo "Resultado", o campo de reembolso aparece como "Não aplicável".

### Coluna "Lote do Associado" na planilha
A exportação de lançamentos ganhou a coluna "Lote do Associado" (o terreno do cliente/fornecedor), logo após o Nome/Razão Social, para os dois perfis.

### Último acesso na tela de Usuários
A lista de usuários passou a mostrar o último acesso de cada um — a data do login mais recente.

### Consulta vê contato e endereço apenas do próprio cadastro
Quem acessa apenas para consulta passa a ver os contatos e endereços somente do seu próprio cliente/fornecedor.

## 2026-10-28

### Editar lançamento não marca mais pagamento sem efetivar
Na edição de um lançamento (Administrador), os campos de pagamento ficam bloqueados até o lançamento ser efetivado. Antes era possível gravar data e valor de pagamento numa linha que continuava Aberta ou Vencida, com cara de paga.

### Novo lançamento começa limpo ao trocar o tipo
Ao trocar o Tipo de Conta na janela de novo lançamento, os clientes/fornecedores e o valor que vinham do tipo anterior são limpos, evitando herdar dados de uma seleção que não vale mais.

## 2026-10-22

### Painel de quem só consulta: basta escolher o mês
No painel de quem acessa apenas para consulta, o filtro de período deixou de pedir início e fim. Agora é um único seletor de mês: o sistema mostra do primeiro ao último dia do mês escolhido. Para a equipe (Administrador e Operador), o filtro De–Até continua igual.

### Receitas antes de Despesas no painel
As duas listas por tipo na parte de baixo do painel trocaram de lado para seguir a ordem dos totais do topo: Receitas à esquerda, Despesas à direita.

### Campo de observação no cadastro de cliente/fornecedor
O cadastro e a edição de cliente/fornecedor ganharam um campo "Observação" para anotações livres. O texto fica guardado no cadastro e aparece somente nessa tela.

## 2026-10-14

### Painel mais limpo e sem rolar de lado no celular
O painel foi reorganizado para caber na tela do celular sem rolagem horizontal. Os totais de Receitas, Despesas e Saldo do período ficam sempre lado a lado, e as listas quebram em linhas em vez de esticar para o lado.

### Filtro de período em uma linha
O seletor de período ficou mais enxuto: um único campo De–Até com o botão Pesquisar. Os atalhos de período (mês atual, último mês, etc.) foram removidos. No celular o botão Pesquisar fica na linha do título e os campos de data descem logo abaixo.

### Estornos / Reembolsos viram lista na Posição atual
A informação de estornos/reembolsos deixou de ser um cartão de total e passou a ser uma lista por tipo (como Receitas e Despesas), agora dentro do bloco "Posição atual". Continua visível apenas para a equipe (Administrador e Operador).

## 2026-10-12

### Desfazer uma etapa do lançamento em dois cliques
No histórico do lançamento, voltar uma etapa (de Pago para Em análise, ou de Em análise para Aberto) agora é em dois cliques: o primeiro troca o botão para "Confirmar" e o segundo conclui. Antes era preciso segurar o botão, o que confundia no celular.

### Campos da edição de lançamento não estouram mais no celular
Na janela de editar lançamento, os campos deixaram de ultrapassar a borda no celular — tudo cabe dentro da janela e continua legível.

### Gerar acesso por documento quando já há acesso por e-mail
No cadastro de cliente/fornecedor, o botão "Gerar acesso" passa a criar o acesso pelo documento (CPF/CNPJ) mesmo quando já existe um usuário vinculado que entra por e-mail. O bloqueio agora é só quando já há um acesso com aquele mesmo documento.

## 2026-10-01

### Primeiro acesso vai direto para o painel
Ao entrar com login e senha, você cai direto no painel — a troca de senha deixou de ser obrigatória no primeiro acesso. O painel já abre carregado com o mês atual.

### Trocar a senha quando quiser
Um botão "Trocar Senha" ao lado do "Sair" abre uma janela para definir uma nova senha a qualquer momento. Basta informar a nova senha e confirmá-la (e um e-mail, se ainda não tiver). Não é mais preciso digitar a senha atual.

### Esqueci minha senha agora pergunta o Login
A recuperação de senha passa a aceitar o seu Login (CPF ou e-mail). Se o Login for reconhecido e tiver e-mail, enviamos o link; caso contrário, uma mensagem clara orienta a corrigir ou procurar um administrador.

### E-mail do usuário e do cliente/fornecedor independentes
Editar ou remover o e-mail de um usuário não altera mais os contatos do cliente/fornecedor vinculado, e vice-versa. O vínculo entre eles permanece; apenas os e-mails deixaram de ser copiados automaticamente.

### Visual único
O tema alternativo foi removido — o sistema passa a usar apenas a identidade visual verde da Associação.

### Restaurar sem e-mail e editar contato na tela de usuários
Agora dá para restaurar um usuário excluído mesmo sem e-mail cadastrado: ao restaurar, o sistema oferece cadastrar um e-mail para notificar ou apenas reativar sem notificação. A modal de edição passou a permitir alterar (ou cadastrar) o e-mail de contato, e a barra de filtros foi reorganizada para a busca ocupar a largura livre — com um layout próprio no celular.

### Acesso por documento (CPF)
É possível gerar o acesso de um morador direto do cadastro, sem depender de e-mail. A senha inicial são os 5 primeiros dígitos do documento e a troca é obrigatória no primeiro login.

### Login único como credencial
A entrada no sistema passa a ser sempre pelo Login (CPF do morador ou e-mail da equipe); o e-mail vira apenas contato e recuperação. Login, e-mail, CPF/CNPJ e RG são únicos, um acesso por cadastro, e o administrador pode editar o Login pela tela de usuários.

### Cadastro com e-mail opcional e filtros na lista
O administrador pode criar um usuário sem e-mail, definindo a senha provisória no próprio modal; o e-mail só é exigido quando se opta por notificar. A lista de usuários ganhou busca e filtros por perfil, cargo e status, e a coluna Nome agora quebra em linhas.

### Recuperação de senha informa o login
Os e-mails de esqueci/redefinir senha e de conta restaurada passam a indicar qual login usar, evitando que quem entra por CPF tente logar pelo e-mail.
