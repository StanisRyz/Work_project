(() => {
    const normalize = (value) => value.toLocaleLowerCase('ru').replaceAll('ё', 'е');

    for (const picker of document.querySelectorAll('[data-routing-picker]')) {
        const count = picker.querySelector('[data-routing-count]');
        const searchArea = picker.querySelector('[data-routing-search]');
        const search = searchArea.querySelector('input');
        const empty = picker.querySelector('[data-routing-empty]');
        const selected = picker.querySelector('[data-routing-selected]');
        const list = selected.querySelector('ul');
        const employees = [...picker.querySelectorAll('[data-routing-option]')].map((row) => {
            const name = row.querySelector('span').textContent.trim();
            return {row, name, searchName: normalize(name), checkbox: row.querySelector('input')};
        });

        if (!employees.length) continue;
        searchArea.hidden = false;

        const updateSelected = () => {
            const checked = employees.filter(({checkbox}) => checkbox.checked);
            count.textContent = 'Выбрано ' + checked.length;
            selected.hidden = !checked.length;
            list.replaceChildren(...checked.map(({name, checkbox}) => {
                const item = document.createElement('li');
                const label = document.createElement('span');
                label.textContent = name;
                const remove = document.createElement('button');
                remove.type = 'button';
                remove.className = 'routing-remove';
                remove.textContent = 'Снять';
                remove.setAttribute('aria-label', 'Снять назначение: ' + name);
                remove.addEventListener('click', () => {
                    const index = [...list.children].indexOf(item);
                    checkbox.checked = false;
                    updateSelected();
                    const buttons = list.querySelectorAll('button');
                    (buttons[Math.min(index, buttons.length - 1)] || search).focus();
                });
                item.append(label, remove);
                return item;
            }));
        };

        search.addEventListener('input', () => {
            const words = normalize(search.value).trim().split(/\s+/);
            for (const employee of employees) {
                employee.row.hidden = !words.every((word) => employee.searchName.includes(word));
            }
            empty.hidden = employees.some(({row}) => !row.hidden);
        });

        search.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            employees.find(({row}) => !row.hidden)?.checkbox.focus();
        });
        picker.addEventListener('change', (event) => {
            if (event.target.matches('[data-routing-option] input')) updateSelected();
        });
        updateSelected();
    }
})();
