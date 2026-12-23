-- Catraca — esquema inicial. Congelado no alicerce: as features não mudam isto sem
-- uma PR de alicerce e nova avaliação.
--
-- Duas decisões carregam regra do brief:
--   * `ingressos.status` usa os MESMOS valores da API (pending/confirmed/declined/
--     cancelled/refunded); o rótulo em português é só de apresentação.
--   * NÃO existe coluna de vagas ocupadas. As vagas ocupadas são derivadas
--     (contagem de pending + confirmed) dentro da transação que trava a linha do
--     evento — é assim que R07 vale sob concorrência (ADR 0002).

create table if not exists usuarios (
    id         text primary key,
    nome       text not null,
    email      text not null,
    senha_hash text not null,
    papel      text not null check (papel in ('participante', 'organizador')),
    criado_em  timestamptz not null default now()
);

create unique index if not exists usuarios_email_unico on usuarios (lower(email));

create table if not exists sessoes (
    token      text primary key,
    usuario_id text not null references usuarios (id) on delete cascade,
    criada_em  timestamptz not null default now(),
    expira_em  timestamptz not null
);

create index if not exists sessoes_usuario on sessoes (usuario_id);
create index if not exists sessoes_expira on sessoes (expira_em);

create table if not exists eventos (
    id             text primary key,
    organizador_id text not null references usuarios (id) on delete cascade,
    nome           text not null,
    inicio         timestamptz not null,
    local          text not null,
    lotacao        integer not null check (lotacao >= 1),
    preco_centavos integer not null check (preco_centavos > 0),
    status         text not null default 'draft'
                   check (status in ('draft', 'published', 'cancelled')),
    cancelado_em   timestamptz,
    criado_em      timestamptz not null default now(),
    atualizado_em  timestamptz not null default now()
);

create index if not exists eventos_organizador on eventos (organizador_id);
create index if not exists eventos_status on eventos (status);

create table if not exists ingressos (
    id                     text primary key,
    codigo                 text not null,
    evento_id              text not null references eventos (id) on delete cascade,
    status                 text not null
                           check (status in ('pending', 'confirmed', 'declined',
                                             'cancelled', 'refunded')),
    canal                  text not null check (canal in ('web', 'partner')),
    comprador_usuario_id   text references usuarios (id) on delete set null,
    comprador_email        text,
    -- Preço vigente NO MOMENTO DA COMPRA (R03, R12). Mudar o preço do evento não
    -- reescreve o passado.
    preco_centavos         integer not null,
    final_cartao           text,
    referencia_pagamento   text,
    check_in_em            timestamptz,
    resposta_do_gateway_em timestamptz,
    criado_em              timestamptz not null default now(),
    atualizado_em          timestamptz not null default now()
);

create unique index if not exists ingressos_codigo_unico on ingressos (codigo);
create index if not exists ingressos_evento on ingressos (evento_id);
create index if not exists ingressos_evento_status on ingressos (evento_id, status);
create index if not exists ingressos_usuario on ingressos (comprador_usuario_id);
create index if not exists ingressos_referencia on ingressos (referencia_pagamento);
