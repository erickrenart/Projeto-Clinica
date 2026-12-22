'use strict';
/* Gestão de Consultório — front-end (JavaScript puro, sem dependências).
   Todo conteúdo vindo do servidor entra na página via textContent (nunca innerHTML). */

// ---------- utilidades ----------
const DIAS_LONGOS = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado'];
const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const STATUS = { AGENDADO: 'Agendado', REALIZADO: 'Realizado', FALTOU: 'Faltou', CANCELADO: 'Cancelado' };
let user = null;

function h(tag, props, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (['value', 'checked', 'disabled', 'hidden', 'selected'].includes(k)) el[k] = v;
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const f of filhos.flat(Infinity)) {
    if (f == null || f === false) continue;
    el.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return el;
}
const trocar = (el, ...filhos) => el.replaceChildren(...filhos.flat(Infinity).filter(f => f != null && f !== false));
const campo = (rotulo, input, classe = '') => h('label', { class: ('campo ' + classe).trim() }, h('span', {}, rotulo), input);
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const hojeISO = () => iso(new Date());
const somaDias = (s, n) => { const [a, m, d] = s.split('-').map(Number); return iso(new Date(a, m - 1, d + n)); };
const fmtData = s => (s ? s.slice(0, 10).split('-').reverse().join('/') : '');
const fmtDataHora = s => (s ? `${fmtData(s)} ${s.slice(11, 16)}` : '');
const fmtCpf = c => (c && c.length === 11 ? `${c.slice(0, 3)}.${c.slice(3, 6)}.${c.slice(6, 9)}-${c.slice(9)}` : c || '');
const diaSemana = s => { const [a, m, d] = s.split('-').map(Number); return DIAS_LONGOS[new Date(a, m - 1, d).getDay()]; };

async function api(metodo, url, corpo, ehForm) {
  const opt = { method: metodo, headers: {}, credentials: 'same-origin' };
  if (corpo && !ehForm) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(corpo); }
  else if (corpo) opt.body = corpo;
  const r = await fetch(url, opt);
  let dados = null;
  try { dados = await r.json(); } catch (e) { /* resposta sem JSON */ }
  if (r.status === 401 && url !== '/api/login') { sessaoExpirada(); throw new Error('Sessão expirada.'); }
  if (!r.ok) { const e = new Error((dados && dados.detail) || 'Algo deu errado. Tente novamente.'); e.status = r.status; e.codigo = dados && dados.codigo; throw e; }
  return dados;
}

function toast(msg, tipo) {
  const t = h('div', { class: 'toast' + (tipo === 'erro' ? ' erro' : '') }, msg);
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), tipo === 'erro' ? 7000 : 3500);
}
const acao = fn => async (...a) => {
  try { await fn(...a); } catch (e) { if (e.message !== 'Sessão expirada.') toast(e.message, 'erro'); }
};

function dialogo(titulo, corpo, botoes) {
  return new Promise(resolve => {
    const d = h('dialog', {}, h('h2', {}, titulo), corpo,
      h('div', { class: 'acoes' }, botoes.map(b => h('button', { type: 'button', class: 'btn ' + (b.classe || ''), onclick: () => d.close(b.valor) }, b.texto))));
    d.addEventListener('close', () => { const v = d.returnValue; d.remove(); resolve(v); });
    document.body.append(d);
    d.showModal();
  });
}
const confirmar = async (msg, textoOk = 'Confirmar', perigo = false) =>
  (await dialogo(textoOk, h('p', {}, msg), [{ texto: 'Voltar', classe: 'sec', valor: 'nao' }, { texto: textoOk, classe: perigo ? 'perigo' : '', valor: 'sim' }])) === 'sim';

function dialogoForm(titulo, corpo, textoOk, aoEnviar) {
  const erro = h('p', { class: 'suave', role: 'alert' });
  const form = h('form', {
    onsubmit: async ev => {
      ev.preventDefault(); erro.textContent = '';
      try { await aoEnviar(); d.close(); } catch (e) { erro.textContent = e.message; }
    },
  }, corpo, erro, h('div', { class: 'acoes' },
    h('button', { type: 'button', class: 'btn sec', onclick: () => d.close() }, 'Cancelar'),
    h('button', { type: 'submit', class: 'btn' }, textoOk)));
  const d = h('dialog', {}, h('h2', {}, titulo), form);
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
}

function tabela(cols, linhas, o = {}) {
  if (!linhas.length) return h('div', { class: 'vazio' }, o.vazio || 'Nada por aqui ainda.');
  return h('div', { class: 'rolagem' }, h('table', {},
    h('thead', {}, h('tr', {}, cols.map(c => h('th', { scope: 'col' }, c.t)))),
    h('tbody', {}, linhas.map(r => {
      const tr = h('tr', { class: [o.aoClicar ? 'clicavel' : '', o.sel && o.sel(r) ? 'sel' : ''].join(' ').trim(), tabindex: o.aoClicar ? '0' : false },
        cols.map(c => h('td', {}, c.f(r))));
      if (o.aoClicar) {
        tr.addEventListener('click', () => o.aoClicar(r));
        tr.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); o.aoClicar(r); } });
      }
      return tr;
    }))));
}
const pilula = s => h('span', { class: 'pilula ' + s }, STATUS[s] || s);

function buscaPaciente(aoEscolher) {
  const entrada = h('input', { type: 'search', placeholder: 'Nome ou CPF do paciente', 'aria-label': 'Buscar paciente', autocomplete: 'off' });
  const res = h('div', { class: 'busca-res', hidden: true });
  let t;
  entrada.addEventListener('input', () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const q = entrada.value.trim();
      if (q.length < 2) { res.hidden = true; return; }
      const lista = await api('GET', '/api/pacientes/busca?q=' + encodeURIComponent(q)).catch(() => []);
      res.replaceChildren(...(lista.length
        ? lista.map(p => h('button', { type: 'button', onclick: () => { res.hidden = true; entrada.value = ''; aoEscolher(p); } },
          p.nome, ' ', h('small', {}, fmtCpf(p.cpf) + (p.tem_plano ? ` (${p.plano})` : ''))))
        : [h('div', { class: 'vazio' }, 'Nenhum paciente encontrado.')]));
      res.hidden = false;
    }, 250);
  });
  return h('div', {}, entrada, res);
}

function cabecalho(titulo, subtitulo, extra) {
  return h('div', { class: 'topo' }, h('div', {}, h('h1', {}, titulo), subtitulo ? h('p', {}, subtitulo) : null), extra || null);
}

// ---------- pacientes ----------
async function pgPacientes(raiz) {
  let lista = [], atual = null;
  const busca = h('input', { type: 'search', placeholder: 'Buscar por nome ou CPF', 'aria-label': 'Buscar paciente' });
  const caixaLista = h('div'), caixaForm = h('div');

  const carregar = acao(async () => { lista = await api('GET', '/api/pacientes?busca=' + encodeURIComponent(busca.value.trim())); desenharLista(); });
  let tb; busca.addEventListener('input', () => { clearTimeout(tb); tb = setTimeout(carregar, 250); });

  function desenharLista() {
    caixaLista.replaceChildren(tabela(
      [{ t: 'Nome', f: r => r.nome }, { t: 'CPF', f: r => fmtCpf(r.cpf) }, { t: 'Plano', f: r => r.tem_plano ? r.plano : 'Particular' }], lista,
      { sel: r => atual && atual.id === r.id, aoClicar: r => { atual = r; desenharLista(); desenharForm(); }, vazio: 'Nenhum paciente encontrado. Use "Novo paciente" para cadastrar.' }));
  }

  function desenharForm() {
    const p = atual || {};
    const f = {
      nome: h('input', { value: p.nome || '', required: 'required' }), cpf: h('input', { value: fmtCpf(p.cpf), inputmode: 'numeric', required: 'required' }),
      rg: h('input', { value: p.rg || '' }), endereco: h('input', { value: p.endereco || '' }),
      tem: h('input', { type: 'checkbox', checked: !!p.tem_plano }), plano: h('input', { value: p.plano || '' }), cart: h('input', { value: p.carteirinha || '' }),
      fRg: h('input', { type: 'file', accept: '.jpg,.jpeg,.png,.webp,.pdf' }), fCart: h('input', { type: 'file', accept: '.jpg,.jpeg,.png,.webp,.pdf' }),
    };
    const alternar = () => { for (const k of ['plano', 'cart', 'fCart']) f[k].disabled = !f.tem.checked; };
    f.tem.addEventListener('change', alternar); alternar();
    const doc = (tipo, tem) => tem ? h('a', { class: 'link', href: `/api/pacientes/${p.id}/documentos/${tipo}`, target: '_blank', rel: 'noopener' }, 'Ver arquivo atual') : h('span', { class: 'ajuda' }, 'Nenhum arquivo enviado.');

    const salvar = acao(async ev => {
      ev.preventDefault();
      const corpo = { nome: f.nome.value, cpf: f.cpf.value, rg: f.rg.value, endereco: f.endereco.value, tem_plano: f.tem.checked, plano: f.plano.value, carteirinha: f.cart.value };
      const r = atual ? await api('PUT', '/api/pacientes/' + atual.id, corpo) : await api('POST', '/api/pacientes', corpo);
      const enviar = async (tipo, input) => {
        if (!input.files.length) return;
        const fd = new FormData(); fd.append('arquivo', input.files[0]);
        await api('POST', `/api/pacientes/${r.id}/documentos/${tipo}`, fd, true);
      };
      let falhou = null;
      try { await enviar('rg', f.fRg); if (f.tem.checked) await enviar('carteirinha', f.fCart); } catch (e) { falhou = e; }
      await carregar(); atual = await api('GET', '/api/pacientes/' + r.id); desenharLista(); desenharForm();
      if (falhou) toast('Paciente salvo, mas o arquivo não foi enviado: ' + falhou.message, 'erro'); else toast('Paciente salvo.');
    });

    const excluir = acao(async () => {
      if (!(await confirmar(`Excluir definitivamente o paciente ${atual.nome}? As fotos dos documentos também serão apagadas.`, 'Excluir paciente', true))) return;
      await api('DELETE', '/api/pacientes/' + atual.id); atual = null; toast('Paciente excluído.'); await carregar(); desenharForm();
    });
    caixaForm.replaceChildren(h('form', { class: 'painel', onsubmit: salvar },
      h('h2', {}, atual ? 'Editar paciente' : 'Novo paciente'),
      h('div', { class: 'grade' },
        campo('Nome completo', f.nome, 'cheio'), campo('CPF', f.cpf), campo('RG', f.rg), campo('Endereço', f.endereco, 'cheio'),
        h('label', { class: 'marcar cheio' }, f.tem, 'Possui plano de saúde'),
        campo('Plano', f.plano), campo('Número da carteirinha', f.cart),
        h('div', { class: 'cheio' }, campo('Foto do RG', f.fRg), doc('rg', p.foto_rg)),
        h('div', { class: 'cheio' }, campo('Foto da carteirinha', f.fCart), doc('carteirinha', p.foto_carteirinha))),
      h('div', { class: 'acoes' }, h('button', { class: 'btn', type: 'submit' }, 'Salvar paciente'),
        atual ? h('button', { class: 'btn perigo', type: 'button', onclick: excluir }, 'Excluir paciente') : null)));
  }

  raiz.append(
    cabecalho('Pacientes', 'Cadastro, plano de saúde e fotos dos documentos.',
      h('button', { class: 'btn', onclick: () => { atual = null; desenharLista(); desenharForm(); } }, 'Novo paciente')),
    h('div', { class: 'duas' }, h('div', { class: 'painel' }, campo('Buscar', busca), h('div', { class: 'espaco' }), caixaLista), caixaForm));
  desenharForm(); await carregar();
}

// ---------- médicos ----------
async function pgMedicos(raiz) {
  let lista = [], atual = null;
  const caixaLista = h('div'), caixaForm = h('div');
  const carregar = acao(async () => { lista = await api('GET', '/api/medicos?todos=true'); desenharLista(); });

  function desenharLista() {
    caixaLista.replaceChildren(tabela(
      [{ t: 'Nome', f: r => r.nome }, { t: 'CRM', f: r => r.crm }, { t: 'Planos atendidos', f: r => r.planos.join(', ') || 'Somente particular' },
        { t: 'Situação', f: r => r.ativo ? 'Ativo' : h('span', { class: 'pilula inativo' }, 'Inativo') }], lista,
      { sel: r => atual && atual.id === r.id, aoClicar: r => { atual = r; desenharLista(); desenharForm(); }, vazio: 'Nenhum médico cadastrado.' }));
  }

  function desenharForm() {
    const m = atual || {};
    const f = { nome: h('input', { value: m.nome || '' }), cpf: h('input', { value: fmtCpf(m.cpf) }), rg: h('input', { value: m.rg || '' }),
      crm: h('input', { value: m.crm || '' }), endereco: h('input', { value: m.endereco || '' }), planos: h('input', { value: (m.planos || []).join(', ') }) };
    const salvar = acao(async ev => {
      ev.preventDefault();
      const corpo = { nome: f.nome.value, cpf: f.cpf.value, rg: f.rg.value, crm: f.crm.value, endereco: f.endereco.value,
        planos: f.planos.value.split(',').map(s => s.trim()).filter(Boolean) };
      const r = atual ? await api('PUT', '/api/medicos/' + atual.id, corpo) : await api('POST', '/api/medicos', corpo);
      await carregar(); atual = lista.find(x => x.id === r.id); desenharLista(); desenharForm(); toast('Médico salvo.');
    });
    const alternar = acao(async () => {
      await api('POST', `/api/medicos/${atual.id}/ativo`, { ativo: !atual.ativo });
      await carregar(); atual = lista.find(x => x.id === atual.id); desenharLista(); desenharForm();
    });
    const excluir = acao(async () => {
      if (!(await confirmar(`Excluir definitivamente o médico ${atual.nome}? Só é possível se ele não tiver consultas, prontuários nem usuário vinculado.`, 'Excluir médico', true))) return;
      await api('DELETE', '/api/medicos/' + atual.id); atual = null; toast('Médico excluído.'); await carregar(); desenharForm();
    });
    caixaForm.replaceChildren(h('form', { class: 'painel', onsubmit: salvar },
      h('h2', {}, atual ? 'Editar médico' : 'Novo médico'),
      h('div', { class: 'grade' }, campo('Nome completo', f.nome, 'cheio'), campo('CPF', f.cpf), campo('RG', f.rg), campo('Número do CRM', f.crm), campo('Endereço', f.endereco),
        h('div', { class: 'cheio' }, campo('Planos atendidos', f.planos), h('p', { class: 'ajuda' }, 'Separe os planos por vírgula. Exemplo: Unimed, Bradesco Saúde.'))),
      h('div', { class: 'acoes' }, h('button', { class: 'btn', type: 'submit' }, 'Salvar médico'),
        atual ? h('button', { class: 'btn ' + (atual.ativo ? 'perigo' : 'sec'), type: 'button', onclick: alternar }, atual.ativo ? 'Inativar médico' : 'Reativar médico') : null,
        atual ? h('button', { class: 'btn perigo', type: 'button', onclick: excluir }, 'Excluir médico') : null)));
  }

  raiz.append(cabecalho('Médicos', 'CRM e planos de saúde atendidos por cada médico.',
    h('button', { class: 'btn', onclick: () => { atual = null; desenharLista(); desenharForm(); } }, 'Novo médico')),
  h('div', { class: 'duas' }, h('div', { class: 'painel' }, caixaLista), caixaForm));
  desenharForm(); await carregar();
}

// ---------- usuários ----------
async function pgUsuarios(raiz) {
  let lista = [], atual = null;
  const medicos = await api('GET', '/api/medicos');
  const caixaLista = h('div'), caixaForm = h('div');
  const carregar = acao(async () => { lista = await api('GET', '/api/usuarios'); desenharLista(); });
  const perfilTxt = p => (p === 'MEDICO' ? 'Médico' : 'Administrativo');

  function desenharLista() {
    caixaLista.replaceChildren(tabela(
      [{ t: 'Nome', f: r => r.nome }, { t: 'Login', f: r => r.login }, { t: 'Perfil', f: r => perfilTxt(r.perfil) },
        { t: 'Médico vinculado', f: r => r.medico || '' }, { t: 'Situação', f: r => r.ativo ? 'Ativo' : h('span', { class: 'pilula inativo' }, 'Inativo') }], lista,
      { sel: r => atual && atual.id === r.id, aoClicar: r => { atual = r; desenharLista(); desenharForm(); } }));
  }

  function desenharForm() {
    const u = atual || {};
    const f = { nome: h('input', { value: u.nome || '' }), login: h('input', { value: u.login || '', disabled: !!atual, autocomplete: 'off' }),
      senha: h('input', { type: 'password', autocomplete: 'new-password' }),
      perfil: h('select', {}, h('option', { value: 'ADMINISTRATIVO' }, 'Administrativo'), h('option', { value: 'MEDICO' }, 'Médico')),
      medico: h('select', {}, h('option', { value: '' }, 'Selecione'), medicos.map(m => h('option', { value: m.id }, `${m.nome} (CRM ${m.crm})`))) };
    f.perfil.value = u.perfil || 'ADMINISTRATIVO'; f.medico.value = u.medico_id || '';
    const alternar = () => { f.medico.disabled = f.perfil.value !== 'MEDICO'; if (f.medico.disabled) f.medico.value = ''; };
    f.perfil.addEventListener('change', alternar); alternar();
    const medicoId = () => (f.medico.value ? Number(f.medico.value) : null);

    const salvar = acao(async ev => {
      ev.preventDefault();
      if (atual) await api('PUT', '/api/usuarios/' + atual.id, { nome: f.nome.value, perfil: f.perfil.value, medico_id: medicoId() });
      else await api('POST', '/api/usuarios', { login: f.login.value, senha: f.senha.value, nome: f.nome.value, perfil: f.perfil.value, medico_id: medicoId() });
      const idAtual = atual && atual.id; await carregar(); if (idAtual) atual = lista.find(x => x.id === idAtual); desenharLista(); desenharForm(); toast('Usuário salvo.');
    });
    const ativo = acao(async () => { await api('POST', `/api/usuarios/${atual.id}/ativo`, { ativo: !atual.ativo }); atual = null; await carregar(); desenharForm(); });
    const redefinir = () => {
      const nova = h('input', { type: 'password', autocomplete: 'new-password', required: 'required' });
      dialogoForm('Redefinir senha de ' + atual.nome, campo('Nova senha (mínimo 6 caracteres)', nova), 'Salvar senha', async () => {
        await api('POST', `/api/usuarios/${atual.id}/senha`, { senha: nova.value }); toast('Senha redefinida.');
      });
    };
    const excluir = acao(async () => {
      if (!(await confirmar(`Excluir definitivamente o usuário ${atual.nome} (${atual.login})? As consultas que ele agendou continuam, sem a indicação de quem agendou. Para apenas bloquear o acesso, use Desativar.`, 'Excluir usuário', true))) return;
      await api('DELETE', '/api/usuarios/' + atual.id); atual = null; toast('Usuário excluído.'); await carregar(); desenharForm();
    });
    caixaForm.replaceChildren(h('form', { class: 'painel', onsubmit: salvar },
      h('h2', {}, atual ? 'Editar usuário' : 'Novo usuário'),
      h('div', { class: 'grade' }, campo('Nome', f.nome, 'cheio'), campo('Login', f.login), atual ? null : campo('Senha', f.senha), campo('Perfil', f.perfil), campo('Médico vinculado', f.medico)),
      h('div', { class: 'acoes' }, h('button', { class: 'btn', type: 'submit' }, atual ? 'Salvar alterações' : 'Criar usuário'),
        atual ? h('button', { class: 'btn sec', type: 'button', onclick: redefinir }, 'Redefinir senha') : null,
        atual && atual.id !== user.id ? h('button', { class: 'btn ' + (atual.ativo ? 'perigo' : 'sec'), type: 'button', onclick: ativo }, atual.ativo ? 'Desativar' : 'Reativar') : null,
        atual && atual.id !== user.id ? h('button', { class: 'btn perigo', type: 'button', onclick: excluir }, 'Excluir usuário') : null)));
  }

  raiz.append(cabecalho('Usuários', 'Quem pode entrar no sistema. Usuários médicos ficam ligados a um médico cadastrado.',
    h('button', { class: 'btn', onclick: () => { atual = null; desenharLista(); desenharForm(); } }, 'Novo usuário')),
  h('div', { class: 'duas' }, h('div', { class: 'painel' }, caixaLista), caixaForm));
  desenharForm(); await carregar();
}

// ---------- agenda: disponibilidade do médico ----------
function agruparPorDia(horarios) {
  const mapa = new Map();
  for (const x of horarios) { if (!mapa.has(x.data)) mapa.set(x.data, []); mapa.get(x.data).push(x); }
  return [...mapa.entries()];
}
const rotuloDia = d => h('div', { class: 'dia-rotulo' }, d.slice(8) + '/' + d.slice(5, 7), h('small', {}, diaSemana(d)));
const legenda = () => h('p', { class: 'legenda' }, h('span', {}, h('i'), 'Livre'), h('span', {}, h('i', { class: 'a' }), 'Agendado'),
  h('span', {}, h('i', { class: 'r' }), 'Realizado'), h('span', {}, h('i', { class: 'f' }), 'Faltou'));

async function pgAgenda(raiz) {
  const ehAdmin = user.perfil === 'ADMINISTRATIVO';
  const hoje = new Date();
  let ano = hoje.getFullYear(), mes = hoje.getMonth() + 1, medicoId = null;
  const selMed = h('select', { 'aria-label': 'Médico' });
  const caixa = h('div'), rotuloMes = h('strong');

  if (ehAdmin) {
    const ms = await api('GET', '/api/medicos');
    selMed.append(h('option', { value: '' }, 'Selecione o médico'), ...ms.map(m => h('option', { value: m.id }, `${m.nome} (CRM ${m.crm})`)));
    selMed.addEventListener('change', () => { medicoId = selMed.value ? Number(selMed.value) : null; listar(); });
  }
  const f = {
    ini: h('input', { type: 'time', value: '08:00' }), fim: h('input', { type: 'time', value: '12:00' }),
    dur: h('input', { type: 'number', value: '30', min: '5', step: '5' }), pi: h('input', { type: 'time' }), pf: h('input', { type: 'time' }),
    data: h('input', { type: 'date', min: hojeISO() }),
  };
  const dias = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'].map((n, i) => ({ i, box: h('input', { type: 'checkbox', checked: i < 5 }), n }));
  const exigeMedico = () => { if (ehAdmin && !medicoId) throw new Error('Selecione o médico antes.'); };
  const comuns = () => ({ medico_id: medicoId, inicio: f.ini.value, fim: f.fim.value, duracao: Number(f.dur.value), pausa_inicio: f.pi.value, pausa_fim: f.pf.value });

  const gerarMes = acao(async () => {
    exigeMedico();
    const r = await api('POST', '/api/agenda/gerar-mes', { ...comuns(), ano, mes, dias_semana: dias.filter(d => d.box.checked).map(d => d.i) });
    toast(r.criados ? `${r.criados} horários criados em ${MESES[mes - 1]}.` : 'Nenhum horário novo: as datas já passaram ou os horários já existem.'); await listar();
  });
  const gerarData = acao(async () => {
    exigeMedico(); if (!f.data.value) throw new Error('Escolha a data.');
    const r = await api('POST', '/api/agenda/gerar-datas', { ...comuns(), datas: [f.data.value] });
    const [a, m] = f.data.value.split('-').map(Number); ano = a; mes = m;
    toast(r.criados ? `${r.criados} horários criados.` : 'Nenhum horário novo nessa data.'); await listar();
  });
  const mover = n => { mes += n; if (mes > 12) { mes = 1; ano++; } if (mes < 1) { mes = 12; ano--; } listar(); };

  const listar = acao(async () => {
    rotuloMes.textContent = `${MESES[mes - 1]} de ${ano}`;
    if (ehAdmin && !medicoId) { caixa.replaceChildren(h('div', { class: 'vazio' }, 'Selecione um médico para ver e definir a agenda.')); return; }
    const ultimo = new Date(ano, mes, 0).getDate(), pad = n => String(n).padStart(2, '0');
    const q = new URLSearchParams({ de: `${ano}-${pad(mes)}-01`, ate: `${ano}-${pad(mes)}-${pad(ultimo)}` });
    if (medicoId) q.set('medico_id', medicoId);
    const hs = await api('GET', '/api/agenda/horarios?' + q);
    if (!hs.length) { caixa.replaceChildren(h('div', { class: 'vazio' }, `Nenhum horário em ${MESES[mes - 1]}. Escolha os dias e o expediente acima e use "Gerar horários do mês".`)); return; }
    caixa.replaceChildren(legenda(), ...agruparPorDia(hs).map(([d, itens]) => h('div', { class: 'dia' }, rotuloDia(d),
      h('div', { class: 'chips' }, itens.map(x => h('button', {
        type: 'button', class: 'chip ' + (x.status || ''), title: x.paciente || 'Horário livre. Clique para remover.',
        onclick: acao(async () => {
          if (x.status) { toast(`${x.hora_inicio} já está com ${x.paciente} (${STATUS[x.status]}).`); return; }
          if (await confirmar(`Remover o horário das ${x.hora_inicio} em ${fmtData(x.data)}?`, 'Remover horário', true)) { await api('DELETE', '/api/agenda/horarios/' + x.id); await listar(); }
        }),
      }, x.hora_inicio, x.paciente ? h('small', {}, x.paciente) : null))))));
  });

  raiz.append(
    cabecalho(ehAdmin ? 'Agenda dos médicos' : 'Minha agenda', 'Defina em quais dias e horários há atendimento. Os horários criados ficam livres para agendamento.',
      ehAdmin ? campo('Médico', selMed) : null),
    h('div', { class: 'painel' }, h('h2', {}, 'Definir disponibilidade'),
      h('div', { class: 'faixa' }, h('div', { class: 'campo' }, h('span', {}, 'Dias da semana'),
        h('div', { class: 'semana' }, dias.map(d => h('label', {}, d.box, h('span', {}, d.n)))))),
      h('div', { class: 'faixa' }, campo('Início', f.ini), campo('Fim', f.fim), campo('Duração (min)', f.dur), campo('Pausa de', f.pi), campo('Pausa até', f.pf)),
      h('div', { class: 'faixa' }, h('button', { class: 'btn', type: 'button', onclick: gerarMes }, 'Gerar horários do mês exibido'),
        campo('Ou numa data específica', f.data), h('button', { class: 'btn sec', type: 'button', onclick: gerarData }, 'Gerar nesta data')),
      h('p', { class: 'ajuda' }, 'Gerar de novo substitui os horários livres dos dias marcados. Consultas já agendadas são mantidas. Datas passadas são ignoradas.')),
    h('div', { class: 'painel' }, h('div', { class: 'mes-nav' },
      h('button', { class: 'btn sec mini', type: 'button', 'aria-label': 'Mês anterior', onclick: () => mover(-1) }, '‹'), rotuloMes,
      h('button', { class: 'btn sec mini', type: 'button', 'aria-label': 'Próximo mês', onclick: () => mover(1) }, '›')), caixa));
  await listar();
}

// ---------- agendamentos (administrativo) ----------
async function pgAgendamentos(raiz) {
  let medicoId = null, horarioSel = null, pacienteSel = null, livres = [];
  const ms = await api('GET', '/api/medicos');
  const selMed = h('select', { 'aria-label': 'Médico' }, h('option', { value: '' }, 'Selecione o médico'), ms.map(m => h('option', { value: m.id }, `${m.nome} (CRM ${m.crm})`)));
  const de = h('input', { type: 'date', value: hojeISO() }), ate = h('input', { type: 'date', value: somaDias(hojeISO(), 30) });
  const obs = h('input', { placeholder: 'Opcional', maxlength: '200' });
  const caixaLivres = h('div'), caixaPac = h('div'), caixaAg = h('div'), resumo = h('p', { class: 'ajuda' });

  const desenharLivres = () => {
    if (!medicoId) { caixaLivres.replaceChildren(h('div', { class: 'vazio' }, 'Selecione um médico para ver os horários livres.')); return; }
    if (!livres.length) { caixaLivres.replaceChildren(h('div', { class: 'vazio' }, 'Sem horários livres neste período. Peça ao médico para liberar a agenda, ou amplie as datas.')); return; }
    caixaLivres.replaceChildren(...agruparPorDia(livres).map(([d, itens]) => h('div', { class: 'dia' }, rotuloDia(d),
      h('div', { class: 'chips' }, itens.map(x => h('button', { type: 'button', class: 'chip' + (horarioSel === x.id ? ' on' : ''),
        'aria-pressed': String(horarioSel === x.id), onclick: () => { horarioSel = x.id; desenharLivres(); atualizarResumo(); } }, x.hora_inicio))))));
  };
  const atualizarResumo = () => {
    const x = livres.find(l => l.id === horarioSel);
    resumo.textContent = `Horário: ${x ? `${fmtData(x.data)} às ${x.hora_inicio}` : 'nenhum selecionado'}. Paciente: ${pacienteSel ? pacienteSel.nome : 'nenhum selecionado'}.`;
  };
  const desenharPac = () => {
    trocar(caixaPac, buscaPaciente(p => { pacienteSel = p; desenharPac(); atualizarResumo(); }),
      pacienteSel ? h('div', { class: 'escolhido' }, h('b', {}, pacienteSel.nome), h('br'), fmtCpf(pacienteSel.cpf), ' — ', pacienteSel.tem_plano ? 'Plano ' + pacienteSel.plano : 'Particular') : null);
  };

  const buscar = acao(async () => {
    medicoId = selMed.value ? Number(selMed.value) : null; horarioSel = null;
    if (!medicoId) { livres = []; desenharLivres(); caixaAg.replaceChildren(); atualizarResumo(); return; }
    if (!de.value || !ate.value) throw new Error('Informe o período.');
    const q = `medico_id=${medicoId}&de=${de.value}&ate=${ate.value}`;
    const agora = new Date(), hh = hojeISO(), hm = String(agora.getHours()).padStart(2, '0') + ':' + String(agora.getMinutes()).padStart(2, '0');
    livres = (await api('GET', `/api/agenda/horarios?${q}&livres=true`)).filter(x => x.data > hh || (x.data === hh && x.hora_inicio > hm));
    const ags = await api('GET', `/api/agendamentos?${q}`);
    desenharLivres(); atualizarResumo();
    caixaAg.replaceChildren(tabela([
      { t: 'Data', f: r => fmtData(r.data) }, { t: 'Hora', f: r => r.hora_inicio }, { t: 'Paciente', f: r => r.paciente },
      { t: 'Atendimento', f: r => r.tipo === 'CONVENIO' ? 'Convênio ' + r.plano : 'Particular' }, { t: 'Situação', f: r => pilula(r.status) },
      { t: '', f: r => r.status === 'AGENDADO' ? h('span', { class: 'acoes' },
        h('button', { class: 'btn perigo mini', type: 'button', onclick: acao(async () => { if (await confirmar(`Cancelar a consulta de ${r.paciente}? O horário volta a ficar livre.`, 'Cancelar consulta', true)) { await api('POST', `/api/agendamentos/${r.id}/cancelar`); toast('Consulta cancelada.'); await buscar(); } }) }, 'Cancelar'),
        h('button', { class: 'btn sec mini', type: 'button', onclick: acao(async () => { await api('POST', `/api/agendamentos/${r.id}/falta`); await buscar(); }) }, 'Marcar falta')) : '' },
    ], ags.filter(a => a.status !== 'CANCELADO'), { vazio: 'Nenhuma consulta neste período.' }));
  });

  const agendar = acao(async () => {
    if (!horarioSel || !pacienteSel) throw new Error('Selecione um horário livre e um paciente.');
    const corpo = { horario_id: horarioSel, paciente_id: pacienteSel.id, obs: obs.value };
    try { await api('POST', '/api/agendamentos', corpo); }
    catch (e) {
      if (e.codigo !== 'PLANO_NAO_ATENDIDO') throw e;
      if (!(await confirmar(`${e.message} Agendar como consulta particular?`, 'Agendar como particular'))) return;
      await api('POST', '/api/agendamentos', { ...corpo, aceitar_particular: true });
    }
    toast(`Consulta de ${pacienteSel.nome} agendada.`); pacienteSel = null; obs.value = ''; desenharPac(); await buscar();
  });

  selMed.addEventListener('change', buscar); de.addEventListener('change', buscar); ate.addEventListener('change', buscar);
  raiz.append(cabecalho('Agendamentos', 'Escolha o médico, um horário livre e o paciente.'),
    h('div', { class: 'faixa' }, campo('Médico', selMed, 'largo'), campo('De', de), campo('Até', ate)),
    h('div', { class: 'duas' },
      h('div', { class: 'painel' }, h('h2', {}, 'Horários livres'), caixaLivres),
      h('div', { class: 'painel' }, h('h2', {}, 'Paciente'), caixaPac, h('div', { class: 'espaco' }), campo('Observação', obs), resumo,
        h('div', { class: 'acoes' }, h('button', { class: 'btn', type: 'button', onclick: agendar }, 'Agendar consulta')))),
    h('div', { class: 'painel' }, h('h2', {}, 'Consultas do período'), caixaAg));
  desenharLivres(); desenharPac(); atualizarResumo();
}

// ---------- atendimento (médico) ----------
async function pgAtendimento(raiz) {
  let atend = null, hist = [], dataSel = hojeISO(), timer = null, sujo = false;
  const data = h('input', { type: 'date', value: dataSel });
  const caixaFila = h('div'), caixaEditor = h('div', { class: 'painel' }), caixaHist = h('div', { class: 'painel' });
  const ids = ['queixa', 'anotacoes', 'diagnostico', 'prescricao'];
  const area = {
    queixa: h('textarea', { rows: '2' }), anotacoes: h('textarea', { rows: '9' }),
    diagnostico: h('textarea', { rows: '2' }), prescricao: h('textarea', { rows: '4' }),
  };
  const estado = h('span', { class: 'estado' });
  const valores = () => Object.fromEntries(ids.map(k => [k, area[k].value]));

  async function salvarRascunho() {
    clearTimeout(timer); if (!atend || atend.status === 'FINALIZADO' || !sujo) return;
    await api('PUT', '/api/atendimentos/' + atend.id, valores()); sujo = false;
    estado.textContent = 'Rascunho salvo às ' + new Date().toTimeString().slice(0, 5) + '.';
  }
  ids.forEach(k => area[k].addEventListener('input', () => {
    sujo = true; estado.textContent = 'Alterações ainda não salvas.'; clearTimeout(timer);
    timer = setTimeout(() => salvarRascunho().catch(e => { estado.textContent = 'Não foi possível salvar: ' + e.message; }), 1500);
  }));

  const carregarFila = acao(async () => {
    dataSel = data.value || hojeISO();
    const ags = (await api('GET', `/api/agendamentos?de=${dataSel}&ate=${dataSel}`)).filter(a => a.status !== 'CANCELADO');
    caixaFila.replaceChildren(ags.length ? h('div', { class: 'fila' }, ags.map(a => h('div', { class: 'fila-item' + (atend && atend.agendamento_id === a.id ? ' ativo' : '') },
      h('b', {}, a.hora_inicio), ' ', pilula(a.status), h('div', {}, a.paciente), h('div', { class: 'ajuda' }, a.tipo === 'CONVENIO' ? 'Convênio ' + a.plano : 'Particular'),
      h('div', { class: 'acoes' }, h('button', { class: 'btn mini', type: 'button', onclick: acao(() => abrir({ agendamento_id: a.id })) }, a.status === 'REALIZADO' ? 'Ver atendimento' : 'Atender')))))
      : h('div', { class: 'vazio' }, `Nenhuma consulta agendada em ${fmtData(dataSel)}.`));
  });

  async function abrir(corpo) {
    await salvarRascunho();
    atend = await api('POST', '/api/atendimentos', corpo); sujo = false;
    ids.forEach(k => { area[k].value = atend[k] || ''; area[k].disabled = atend.status === 'FINALIZADO'; });
    estado.textContent = ''; desenharEditor();
    hist = (await api('GET', `/api/pacientes/${atend.paciente_id}/historico`)).filter(x => x.id !== atend.id); desenharHist(null);
    carregarFila();
  }

  const finalizar = acao(async () => {
    if (!(await confirmar('Depois de finalizado, o registro não poderá ser editado.', 'Finalizar atendimento'))) return;
    clearTimeout(timer);
    atend = { ...(await api('POST', `/api/atendimentos/${atend.id}/finalizar`, valores())), paciente: atend.paciente };
    ids.forEach(k => { area[k].disabled = true; }); sujo = false; estado.textContent = ''; desenharEditor(); carregarFila(); toast('Atendimento finalizado.');
  });
  const salvarManual = acao(async () => { sujo = true; await salvarRascunho(); toast('Rascunho salvo.'); });

  function desenharEditor() {
    if (!atend) { trocar(caixaEditor, h('h2', {}, 'Atendimento'), h('div', { class: 'vazio' }, 'Escolha uma consulta na agenda do dia, ou busque um paciente para atender sem agendamento.')); return; }
    const fim = atend.status === 'FINALIZADO';
    trocar(caixaEditor, 
      h('div', { class: 'editor-topo' }, h('h2', {}, atend.paciente), fim ? h('span', { class: 'pilula REALIZADO' }, 'Finalizado em ' + fmtDataHora(atend.fim)) : estado),
      campo('Queixa ou motivo da consulta', area.queixa), h('div', { class: 'espaco' }), campo('Anotações do atendimento', area.anotacoes), h('div', { class: 'espaco' }),
      campo('Diagnóstico', area.diagnostico), h('div', { class: 'espaco' }), campo('Prescrição e conduta', area.prescricao),
      fim ? null : h('div', { class: 'acoes' }, h('button', { class: 'btn sec', type: 'button', onclick: salvarManual }, 'Salvar rascunho'),
        h('button', { class: 'btn', type: 'button', onclick: finalizar }, 'Finalizar atendimento')));
  }

  function desenharHist(selecionado) {
    trocar(caixaHist, h('h2', {}, 'Histórico do paciente'), atend ? tabela(
      [{ t: 'Data', f: r => fmtData(r.inicio) }, { t: 'Médico', f: r => r.medico }, { t: 'Diagnóstico', f: r => r.diagnostico || '' }], hist,
      { vazio: 'Nenhum atendimento anterior registrado.', sel: r => selecionado && selecionado.id === r.id, aoClicar: r => desenharHist(r) }) : h('div', { class: 'vazio' }, 'Abra um atendimento para ver o histórico.'),
    selecionado ? h('div', { class: 'hist-det' },
      `${selecionado.medico}, ${fmtDataHora(selecionado.inicio)}\n\nQueixa:\n${selecionado.queixa || ''}\n\nAnotações:\n${selecionado.anotacoes || ''}\n\nDiagnóstico:\n${selecionado.diagnostico || ''}\n\nPrescrição:\n${selecionado.prescricao || ''}`) : null);
  }

  data.addEventListener('change', carregarFila);
  raiz.append(cabecalho('Atendimento', 'Abra a consulta, registre o prontuário e finalize.'),
    h('div', { class: 'painel' }, h('div', { class: 'faixa' }, campo('Agenda do dia', data),
      h('div', { class: 'campo largo' }, h('span', {}, 'Atender sem agendamento'), buscaPaciente(acao(p => abrir({ paciente_id: p.id}))))), caixaFila),
    h('div', { class: 'duas' }, caixaEditor, caixaHist));
  desenharEditor(); desenharHist(null); await carregarFila();
}

// ---------- estrutura: login, menu, rotas ----------
const ROTAS = {
  ADMINISTRATIVO: [['agendamentos', 'Agendamentos', pgAgendamentos], ['pacientes', 'Pacientes', pgPacientes], ['medicos', 'Médicos', pgMedicos],
    ['agenda', 'Agenda dos médicos', pgAgenda], ['usuarios', 'Usuários', pgUsuarios]],
  MEDICO: [['atendimento', 'Atendimento', pgAtendimento], ['agenda', 'Minha agenda', pgAgenda]],
};

function mostrarLogin(aviso) {
  user = null;
  const login = h('input', { autocomplete: 'username', required: 'required' }), senha = h('input', { type: 'password', autocomplete: 'current-password', required: 'required' });
  const erro = h('p', { class: 'erro', role: 'alert' }, aviso || '');
  const entrar = async ev => {
    ev.preventDefault(); erro.textContent = '';
    try { user = await api('POST', '/api/login', { login: login.value, senha: senha.value }); location.hash = ''; mostrarShell(); }
    catch (e) { erro.textContent = e.message; senha.value = ''; senha.focus(); }
  };
  document.getElementById('app').replaceChildren(h('div', { class: 'login' },
    h('form', { onsubmit: entrar }, h('h1', {}, 'Consultório'), h('p', { class: 'suave' }, 'Entre com seu login para continuar.'),
      campo('Login', login), campo('Senha', senha), erro, h('button', { class: 'btn', type: 'submit' }, 'Entrar'))));
  login.focus();
}
const sessaoExpirada = () => { if (user) mostrarLogin('Sua sessão expirou. Entre novamente.'); };

function mostrarShell() {
  const rotas = ROTAS[user.perfil];
  const nav = h('nav', { 'aria-label': 'Principal' }, rotas.map(([id, nome]) => h('a', { href: '#/' + id, 'data-rota': id }, nome)));
  const main = h('main', { id: 'conteudo' });
  const alterarSenha = () => {
    const a = h('input', { type: 'password', autocomplete: 'current-password', required: 'required' }), n = h('input', { type: 'password', autocomplete: 'new-password', required: 'required' });
    dialogoForm('Alterar senha', h('div', { class: 'grade' }, campo('Senha atual', a, 'cheio'), campo('Nova senha (mínimo 6 caracteres)', n, 'cheio')), 'Salvar senha',
      async () => { await api('PUT', '/api/me/senha', { atual: a.value, nova: n.value }); toast('Senha alterada.'); });
  };
  const sair = async () => { await api('POST', '/api/logout').catch(() => {}); mostrarLogin(); };
  document.getElementById('app').replaceChildren(h('div', { class: 'shell' },
    h('aside', { class: 'lateral' }, h('div', { class: 'marca' }, 'Consultório', h('small', {}, user.perfil === 'MEDICO' ? 'Área do médico' : 'Área administrativa')), nav,
      h('div', { class: 'usuario' }, h('strong', {}, user.nome), h('button', { type: 'button', onclick: alterarSenha }, 'Alterar senha'), h('button', { type: 'button', onclick: sair }, 'Sair'))),
    main));
  mostrarRota();
}

async function mostrarRota() {
  if (!user) return;
  const rotas = ROTAS[user.perfil];
  const id = location.hash.replace('#/', '');
  const [rid, , pagina] = rotas.find(r => r[0] === id) || rotas[0];
  document.querySelectorAll('nav a').forEach(a => { if (a.dataset.rota === rid) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  const main = document.getElementById('conteudo');
  const raiz = h('div'); main.replaceChildren(raiz);
  try { await pagina(raiz); } catch (e) { if (e.message !== 'Sessão expirada.') raiz.append(h('div', { class: 'vazio' }, 'Não foi possível carregar esta tela: ' + e.message)); }
}
window.addEventListener('hashchange', mostrarRota);

(async () => {
  try { user = await api('GET', '/api/me'); mostrarShell(); } catch (e) { mostrarLogin(); }
})();