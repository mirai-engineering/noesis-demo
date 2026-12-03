const go = document.querySelector('#go');
const button = go?.querySelector('button');
const progress = document.querySelector('#inference-progress');
const label = button?.textContent;
let submitting = false;

document.addEventListener('submit', event => {
  if (submitting) {
    event.preventDefault();
    return;
  }
  submitting = true;
  if (event.target === go) {
    button.disabled = true;
    button.textContent = 'Evaluating…';
    progress.textContent = 'Waiting for OpenRouter. Each person takes two requests.';
  }
});

window.addEventListener('pageshow', () => {
  submitting = false;
  if (button) {
    button.disabled = false;
    button.textContent = label;
    progress.textContent = '';
  }
});
