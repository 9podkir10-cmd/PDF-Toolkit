import { invoke } from "@tauri-apps/api/core";

interface SearchMatch {
    x: number;
    y: number;
    width: number;
    height: number;
}

let currentPage = 0;
let totalPages = 0;
let zoomFactor = 1.0;

window.addEventListener("DOMContentLoaded", () => {
    // Получаем элементы
    const pathInput = document.getElementById("pdf-path") as HTMLInputElement;
    const openBtn = document.getElementById("btn-open") as HTMLButtonElement;
    const pdfImage = document.getElementById("pdf-image") as HTMLImageElement;
    const pageNumberLabel = document.getElementById("page-number") as HTMLSpanElement;
    const pdfContainer = document.getElementById("pdf-container") as HTMLDivElement;
    
    const prevBtn = document.getElementById("prev-page") as HTMLButtonElement;
    const nextBtn = document.getElementById("next-page") as HTMLButtonElement;
    const zoomInBtn = document.getElementById("zoom-in") as HTMLButtonElement;
    const zoomOutBtn = document.getElementById("zoom-out") as HTMLButtonElement;
    
    const searchBtn = document.getElementById("search-btn") as HTMLButtonElement;
    const searchQueryInput = document.getElementById("search-query") as HTMLInputElement;
    
    // Заглушки для кнопок из ТЗ
    document.getElementById("btn-scan")?.addEventListener("click", () => alert("Сканирование в разработке"));
    document.getElementById("btn-export")?.addEventListener("click", () => alert("Экспорт в разработке"));

    // Удаление старых подсветок
    function removeExistingHighlights() {
        const highlights = pdfContainer.querySelectorAll(".search-highlight");
        highlights.forEach(h => h.remove());
    }

    // Применение зума (картинка и подсветки)
    function applyZoom() {
        pdfImage.style.transform = `scale(${zoomFactor})`;
        
        const highlights = pdfContainer.querySelectorAll(".search-highlight") as NodeListOf<HTMLElement>;
        highlights.forEach(h => {
            const bx = parseFloat(h.dataset.x || "0");
            const by = parseFloat(h.dataset.y || "0");
            const bw = parseFloat(h.dataset.w || "0");
            const bh = parseFloat(h.dataset.h || "0");
            
            h.style.left = `${bx * zoomFactor}px`;
            h.style.top = `${by * zoomFactor}px`;
            h.style.width = `${bw * zoomFactor}px`;
            h.style.height = `${bh * zoomFactor}px`;
        });
    }

    // Рендер страницы
    async function renderCurrentPage() {
        if (totalPages === 0) return;
        try {
            pageNumberLabel.textContent = `${currentPage + 1} / ${totalPages}`;
            const b64Data = await invoke<string>("render_page", {
                path: pathInput.value,
                pageIndex: currentPage
            });
            
            pdfImage.src = `data:image/png;base64,${b64Data}`;
            removeExistingHighlights();
            applyZoom();
        } catch (e) {
            console.error(`Ошибка рендеринга: ${e}`);
        }
    }

    // Открытие PDF
    openBtn.addEventListener("click", async () => {
        const path = pathInput.value.trim();
        if (!path) return alert("Введите путь к файлу!");
        
        try {
            const count = await invoke<number>("open_pdf", { path: path });
            totalPages = count;
            currentPage = 0;
            zoomFactor = 1.0;
            await renderCurrentPage();
        } catch (e) {
            alert(`Ошибка открытия: ${e}`);
        }
    });

    // Навигация
    prevBtn.addEventListener("click", async () => {
        if (currentPage > 0) { currentPage--; await renderCurrentPage(); }
    });

    nextBtn.addEventListener("click", async () => {
        if (currentPage < totalPages - 1) { currentPage++; await renderCurrentPage(); }
    });

    // Зум
    zoomInBtn.addEventListener("click", () => { zoomFactor += 0.2; applyZoom(); });
    zoomOutBtn.addEventListener("click", () => { if (zoomFactor > 0.4) { zoomFactor -= 0.2; applyZoom(); } });

    // Поиск
    searchBtn.addEventListener("click", async () => {
        const query = searchQueryInput.value.trim();
        if (!query) { removeExistingHighlights(); return; }
        
        removeExistingHighlights();
        
        try {
            const matches = await invoke<SearchMatch[]>("search_pdf", {
                path: pathInput.value,
                pageIndex: currentPage,
                query: query
            });
            
            matches.forEach(match => {
                const highlight = document.createElement("div");
                highlight.className = "search-highlight";
                
                // Сохраняем базовые координаты для пересчета при зуме
                highlight.dataset.x = match.x.toString();
                highlight.dataset.y = match.y.toString();
                highlight.dataset.w = match.width.toString();
                highlight.dataset.h = match.height.toString();
                
                highlight.style.left = `${match.x * zoomFactor}px`;
                highlight.style.top = `${match.y * zoomFactor}px`;
                highlight.style.width = `${match.width * zoomFactor}px`;
                highlight.style.height = `${match.height * zoomFactor}px`;
                
                pdfContainer.appendChild(highlight);
            });
        } catch (e) {
            alert(`Ошибка поиска: ${e}`);
        }
    });
});