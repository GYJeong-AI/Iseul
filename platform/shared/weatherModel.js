const finite = (v,min,max) => typeof v === 'number' && Number.isFinite(v) && v >= min && v <= max;
export function weatherLocation(raw) {
    let x;try { x=typeof raw==='string' ? JSON.parse(raw) : raw; } catch (_) { return null; }
    if (!x || !finite(x.latitude,-90,90) || !finite(x.longitude,-180,180) || typeof x.name!=='string' || !x.name.trim()) return null;
    const name=x.name.replace(/[\0-\x1f\x7f]/g,'').trim().slice(0,120);if(!name)return null;
    return {name,latitude:x.latitude,longitude:x.longitude,
        timezone:typeof x.timezone==='string' && /^[A-Za-z_+\-/0-9]{1,80}$/.test(x.timezone)?x.timezone:'UTC'};
}
export function weatherKey(location, unit) { return `${location.latitude},${location.longitude}:${unit}`; }
export function weatherUrl(location, unit='celsius') {
    if (!weatherLocation(location) || !['celsius','fahrenheit'].includes(unit)) throw new Error('날씨 지역을 선택하세요.');
    return 'https://api.open-meteo.com/v1/forecast?'+
        `latitude=${location.latitude}&longitude=${location.longitude}&temperature_unit=${unit}&timezone=auto&timeformat=unixtime&forecast_days=2`+
        '&current=temperature_2m,apparent_temperature,weather_code&hourly=temperature_2m,precipitation_probability&daily=temperature_2m_max,temperature_2m_min';
}
export function weatherSearchUrl(term, language='en') {
    term=String(term).trim();if(term.length<2 || term.length>100)throw new Error('검색할 지역을 두 글자 이상 입력하세요.');
    return `https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(term)}&count=6&language=${['ko','en','ja'].includes(language)?language:'en'}&format=json`;
}
export function weatherSearchResults(json) {
    if (!json || (json.results!==undefined&&!Array.isArray(json.results)))throw new Error('지역 검색 응답을 확인할 수 없습니다.');
    return (json.results??[]).slice(0,6).map(x=>weatherLocation({...x,name:[x.name,x.admin1,x.country].filter(Boolean).filter((v,i,a)=>a.indexOf(v)===i).join(', ')})).filter(Boolean);
}
export function weatherData(json, unit='celsius') {
    const current=json?.current,daily=json?.daily,hourly=json?.hourly;
    if (!current || !finite(current.time,0,1e11) || !finite(current.temperature_2m,-150,180) || !finite(current.apparent_temperature,-180,220) ||
        !Number.isInteger(current.weather_code) || !finite(daily?.temperature_2m_max?.[0],-150,180) || !finite(daily?.temperature_2m_min?.[0],-150,180) ||
        !Array.isArray(hourly?.time) || !Array.isArray(hourly.temperature_2m) || !['°C','°F'].includes(json.current_units?.temperature_2m) ||
        json.current_units.temperature_2m!==(unit==='fahrenheit'?'°F':'°C'))throw new Error('날씨 응답을 확인할 수 없습니다.');
    const hours=hourly.time.slice(0,48).map((time,i)=>({time,temp:hourly.temperature_2m[i],rain:hourly.precipitation_probability?.[i]}))
        .filter(x=>finite(x.time,0,1e11)&&finite(x.temp,-150,180)&&x.time>=current.time);
    return {time:current.time,temp:current.temperature_2m,feels:current.apparent_temperature,code:current.weather_code,
        high:daily.temperature_2m_max[0],low:daily.temperature_2m_min[0],unit:json.current_units.temperature_2m,
        timezone:weatherLocation({name:'x',latitude:0,longitude:0,timezone:json.timezone})?.timezone??'UTC',
        hours:hours.filter((_x,i)=>i%3===0).slice(0,4).map(x=>({...x,rain:finite(x.rain,0,100)?x.rain:null}))};
}
export function weatherCondition(code) {
    if (code===0)return ['맑음','weather-clear-symbolic'];
    if (code===1||code===2)return ['대체로 맑음','weather-few-clouds-symbolic'];
    if (code===3)return ['흐림','weather-overcast-symbolic'];
    if (code===45||code===48)return ['안개','weather-fog-symbolic'];
    if ([71,73,75,77,85,86].includes(code))return ['눈','weather-snow-symbolic'];
    if ([95,96,99].includes(code))return ['뇌우','weather-storm-symbolic'];
    if ([51,53,55,56,57,61,63,65,66,67,80,81,82].includes(code))return ['비','weather-showers-symbolic'];
    return ['날씨','weather-overcast-symbolic'];
}
export const WEATHER_EXAMPLE={time:1793696400,temp:18,feels:17,code:2,high:21,low:12,unit:'°C',timezone:'Asia/Seoul',
    hours:[{time:1793696400,temp:19,rain:20},{time:1793707200,temp:18,rain:20},{time:1793718000,temp:16,rain:10},{time:1793728800,temp:14,rain:10}]};
