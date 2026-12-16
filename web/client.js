const messages = document.querySelector('#messages');
const items = document.querySelector('#items');
const total = document.querySelector('#total');
const emptyCart = document.querySelector('#empty-cart');
const orderStatus = document.querySelector('#order-status');
const form = document.querySelector('#composer');
const input = document.querySelector('#message');
const send = document.querySelector('#send');
const newChat = document.querySelector('#new-chat');
const messageError = document.querySelector('#message-error');
const feedback = document.querySelector('#feedback');
let revision;

function setMessageError(visible) {
  messageError.hidden = !visible;
  if (visible) {
    input.setAttribute('aria-invalid', 'true');
    input.setAttribute('aria-describedby', messageError.id);
  } else {
    input.removeAttribute('aria-invalid');
    input.removeAttribute('aria-describedby');
  }
}

function element(tag, className, content) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = content;
  return node;
}

function render(state) {
  revision = state.revision;
  messages.replaceChildren(...state.messages.map(({ role, text }) => {
    const entry = element('div', `message ${role}`, '');
    entry.append(element('span', 'speaker', role === 'user' ? 'You' : 'Pizza bot'));
    entry.append(element('span', 'text', text));
    return entry;
  }));
  messages.scrollTop = messages.scrollHeight;

  items.replaceChildren(...state.cart.map(({ kind, size, qty }) => {
    const row = document.createElement('li');
    const details = document.createElement('div');
    details.append(element('span', 'item-type', kind), element('span', 'item-size', size));
    row.append(details, element('strong', 'quantity', `× ${qty}`));
    return row;
  }));
  emptyCart.hidden = state.cart.length > 0;
  total.textContent = `${state.total} / 3`;
  orderStatus.hidden = !state.order;
  orderStatus.textContent = state.order ? `Order #${state.order.id} placed` : '';
}

async function request(path, options) {
  send.disabled = true;
  newChat.disabled = true;
  feedback.hidden = true;
  try {
    const response = await fetch(path, options);
    const state = await response.json();
    if (!response.ok) {
      throw new Error(state.error);
    }
    render(state);
    return true;
  } catch (error) {
    feedback.textContent = error instanceof TypeError ? 'Could not connect to the local app.' : error.message;
    feedback.hidden = false;
    return false;
  } finally {
    send.disabled = false;
    newChat.disabled = false;
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (send.disabled) {
    return;
  }
  const message = input.value.trim();
  if (!message) {
    feedback.hidden = true;
    setMessageError(true);
    input.focus();
    return;
  }
  setMessageError(false);
  const succeeded = await request('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, revision }),
  });
  if (succeeded && input.value.trim() === message) {
    input.value = '';
  }
  input.focus();
});

input.addEventListener('input', () => {
  if (input.value.trim() && !messageError.hidden) {
    setMessageError(false);
  }
});

newChat.addEventListener('click', async () => {
  if (await request('/api/new', { method: 'POST' })) {
    input.value = '';
    setMessageError(false);
    input.focus();
  }
});

request('/api/chat');
