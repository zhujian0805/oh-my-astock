import html2canvas from 'html2canvas';
import { jsPDF } from 'jspdf';

export async function downloadReport(article: HTMLElement, title: string) {
  const breakpoints: number[] = [];
  const canvas = await html2canvas(article, {
    backgroundColor: '#ffffff',
    windowWidth: 1000,
    scale: 2,
    onclone(doc, report) {
      // Move the copy outside the app shell so scroll containers cannot clip the report.
      doc.body.append(report);
      report.classList.add('st-pdf');
      const guide = report.querySelector<HTMLElement>('#trading-guide');
      if (guide) {
        guide.hidden = false;
        report.append(guide);
      }
      const top = report.getBoundingClientRect().top;
      report.querySelectorAll('h2, h3, p, li, tr, svg, .st-grid, .vol-plot').forEach((element) => {
        breakpoints.push(element.getBoundingClientRect().top - top);
      });
    },
  });
  const pdf = new jsPDF({ format: 'a4', unit: 'mm', compress: true });
  pdf.setProperties({ title });
  const margin = 12;
  const width = pdf.internal.pageSize.getWidth() - 2 * margin;
  const height = pdf.internal.pageSize.getHeight() - 2 * margin - 6;
  const pxPerMm = canvas.width / width;
  const pageHeight = Math.floor(height * pxPerMm);
  const page = document.createElement('canvas');
  page.width = canvas.width;
  const ctx = page.getContext('2d');
  if (!ctx || !canvas.width || !canvas.height) throw new Error('Empty report');
  const breaks = breakpoints.map((y) => Math.floor(y * 2)).sort((a, b) => a - b);
  let start = 0;
  while (start < canvas.height) {
    const limit = Math.min(start + pageHeight, canvas.height);
    const candidates = breaks.filter((y) => y <= limit && y > start + pageHeight * 0.65);
    const end = limit === canvas.height ? limit : (candidates[candidates.length - 1] ?? limit);
    if (start > 0) pdf.addPage();
    page.height = end - start;
    ctx.drawImage(canvas, 0, start, page.width, page.height, 0, 0, page.width, page.height);
    pdf.addImage(page, 'PNG', margin, margin, width, page.height / pxPerMm);
    start = end;
  }
  const count = pdf.getNumberOfPages();
  for (let n = 1; n <= count; n++) {
    pdf.setPage(n);
    pdf.setFontSize(9);
    pdf.text(
      `${n} / ${count}`,
      pdf.internal.pageSize.getWidth() - margin,
      pdf.internal.pageSize.getHeight() - margin,
      { align: 'right' }
    );
  }
  pdf.save(`${title}.pdf`);
}
