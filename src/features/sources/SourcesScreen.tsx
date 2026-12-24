import { ar } from '../../i18n/ar';
import './sources-screen.css';

interface SourceRow {
  readonly layer: string;
  readonly source: string;
  readonly date: string;
  readonly gap: string;
}

/** Every row here is transcribed from the paper (docs/, sections 4 and 9.2), with its date and gap. */
const ROWS: readonly SourceRow[] = [
  {
    layer: 'الخريطة الجيولوجية',
    source:
      'YGSMRB، خريطة أساسية 1:1,000,000 في OneGeology، ومجموعة 1:50,000 و1:100,000 في مكتبة وثائق المياه اليمنية',
    date: '—',
    gap: 'ورقية أو ممسوحة ضوئيًا: تحتاج رقمنة وتسجيلًا جغرافيًا قبل أن تدخل التطبيق',
  },
  {
    layer: 'سجلات الآبار وشبكة الرصد',
    source: 'NWRA: جرد تجاوز 60,000 بئر في الأحواض الحرجة، وأكثر من 850 محطة رصد (عرض 2009)',
    date: '1996–2021',
    gap: 'الرصد توقف في الحرب وعاد جزئيًا أواخر 2021 بـ8 أجهزة في تهامة ثم 4 في 2022؛ الجرد غير متاح كبيانات مفتوحة على مستوى البئر',
  },
  {
    layer: 'دراسات الأحواض',
    source:
      'USGS Open-File 80-774 (عمران)، JICA (صنعاء)، TNO-DGV (صعدة)، UNDP (صعدة والبقع وأذنة والبيضاء)، البنك الدولي/HYDROSULT، وادي زبيد، أحواض إب، تعز',
    date: '1980–2025',
    gap: 'قياسات VES واختبارات ضخ أُجريت ولم تُنشر بياناتها الخام',
  },
  {
    layer: 'المنتجات الفضائية',
    source:
      'Landsat 8/9 (30 م)، Sentinel-2 (10–60 م)، Sentinel-1 (20×5 م)، SRTM 30 م، GRACE وGRACE-FO (~300 كم)',
    date: '2000–الآن',
    gap: 'SRTM مسح 2000 وفيه ثغرات؛ ما هو أدق من 30 م تجاري غير مجاني',
  },
  {
    layer: 'الهبوط الأرضي',
    source:
      'InSAR متعدد الأزمنة: أكثر من 14 سم/سنة شمال صنعاء (2003–2008)، وأكثر من 30 سم/سنة شمال مأرب (2007–2011)',
    date: '2003–2011',
    gap: 'يحتاج معالجة متخصصة على الخادم؛ لا يُحسب على الهاتف',
  },
  {
    layer: 'التراخيص',
    source: 'قانون المياه 33/2002 وتعديله 41/2006، وقرار رئيس الوزراء 277/2004',
    date: '2002–2006',
    gap: 'الرسوم ومدة الإجراء متروكة للائحة التنفيذية، ولا مصدر عام يحددها',
  },
];

export function SourcesScreen() {
  return (
    <section aria-labelledby="sources-title">
      <h1 id="sources-title" className="sources__title">
        {ar.sources.title}
      </h1>
      <p className="sources__lead">{ar.sources.lead}</p>

      <div className="card">
        <table className="sources__table">
          <caption>{ar.sources.caption}</caption>
          <thead>
            <tr>
              {ar.sources.columns.map((column) => (
                <th key={column} scope="col">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.layer}>
                <th scope="row">{row.layer}</th>
                <td>{row.source}</td>
                <td className="sources__date">{row.date}</td>
                <td className="sources__gap">{row.gap}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
