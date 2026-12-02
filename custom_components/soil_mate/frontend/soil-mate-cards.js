// Soil Mate cards. Source: cards/ in https://github.com/rumil/soil-mate (MIT).
var L=globalThis,B=L.ShadowRoot&&(L.ShadyCSS===void 0||L.ShadyCSS.nativeShadow)&&"adoptedStyleSheets"in Document.prototype&&"replace"in CSSStyleSheet.prototype,tt=Symbol(),$t=new WeakMap,T=class{constructor(t,e,s){if(this._$cssResult$=!0,s!==tt)throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");this.cssText=t,this.t=e}get styleSheet(){let t=this.o,e=this.t;if(B&&t===void 0){let s=e!==void 0&&e.length===1;s&&(t=$t.get(e)),t===void 0&&((this.o=t=new CSSStyleSheet).replaceSync(this.cssText),s&&$t.set(e,t))}return t}toString(){return this.cssText}},xt=r=>new T(typeof r=="string"?r:r+"",void 0,tt),v=(r,...t)=>{let e=r.length===1?r[0]:t.reduce((s,i,n)=>s+(o=>{if(o._$cssResult$===!0)return o.cssText;if(typeof o=="number")return o;throw Error("Value passed to 'css' function must be a 'css' function result: "+o+". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.")})(i)+r[n+1],r[0]);return new T(e,r,tt)},yt=(r,t)=>{if(B)r.adoptedStyleSheets=t.map(e=>e instanceof CSSStyleSheet?e:e.styleSheet);else for(let e of t){let s=document.createElement("style"),i=L.litNonce;i!==void 0&&s.setAttribute("nonce",i),s.textContent=e.cssText,r.appendChild(s)}},et=B?r=>r:r=>r instanceof CSSStyleSheet?(t=>{let e="";for(let s of t.cssRules)e+=s.cssText;return xt(e)})(r):r;var{is:Xt,defineProperty:te,getOwnPropertyDescriptor:ee,getOwnPropertyNames:se,getOwnPropertySymbols:ie,getPrototypeOf:re}=Object,I=globalThis,bt=I.trustedTypes,ne=bt?bt.emptyScript:"",oe=I.reactiveElementPolyfillSupport,D=(r,t)=>r,st={toAttribute(r,t){switch(t){case Boolean:r=r?ne:null;break;case Object:case Array:r=r==null?r:JSON.stringify(r)}return r},fromAttribute(r,t){let e=r;switch(t){case Boolean:e=r!==null;break;case Number:e=r===null?null:Number(r);break;case Object:case Array:try{e=JSON.parse(r)}catch{e=null}}return e}},Ct=(r,t)=>!Xt(r,t),wt={attribute:!0,type:String,converter:st,reflect:!1,useDefault:!1,hasChanged:Ct};Symbol.metadata??=Symbol("metadata"),I.litPropertyMetadata??=new WeakMap;var $=class extends HTMLElement{static addInitializer(t){this._$Ei(),(this.l??=[]).push(t)}static get observedAttributes(){return this.finalize(),this._$Eh&&[...this._$Eh.keys()]}static createProperty(t,e=wt){if(e.state&&(e.attribute=!1),this._$Ei(),this.prototype.hasOwnProperty(t)&&((e=Object.create(e)).wrapped=!0),this.elementProperties.set(t,e),!e.noAccessor){let s=Symbol(),i=this.getPropertyDescriptor(t,s,e);i!==void 0&&te(this.prototype,t,i)}}static getPropertyDescriptor(t,e,s){let{get:i,set:n}=ee(this.prototype,t)??{get(){return this[e]},set(o){this[e]=o}};return{get:i,set(o){let d=i?.call(this);n?.call(this,o),this.requestUpdate(t,d,s)},configurable:!0,enumerable:!0}}static getPropertyOptions(t){return this.elementProperties.get(t)??wt}static _$Ei(){if(this.hasOwnProperty(D("elementProperties")))return;let t=re(this);t.finalize(),t.l!==void 0&&(this.l=[...t.l]),this.elementProperties=new Map(t.elementProperties)}static finalize(){if(this.hasOwnProperty(D("finalized")))return;if(this.finalized=!0,this._$Ei(),this.hasOwnProperty(D("properties"))){let e=this.properties,s=[...se(e),...ie(e)];for(let i of s)this.createProperty(i,e[i])}let t=this[Symbol.metadata];if(t!==null){let e=litPropertyMetadata.get(t);if(e!==void 0)for(let[s,i]of e)this.elementProperties.set(s,i)}this._$Eh=new Map;for(let[e,s]of this.elementProperties){let i=this._$Eu(e,s);i!==void 0&&this._$Eh.set(i,e)}this.elementStyles=this.finalizeStyles(this.styles)}static finalizeStyles(t){let e=[];if(Array.isArray(t)){let s=new Set(t.flat(1/0).reverse());for(let i of s)e.unshift(et(i))}else t!==void 0&&e.push(et(t));return e}static _$Eu(t,e){let s=e.attribute;return s===!1?void 0:typeof s=="string"?s:typeof t=="string"?t.toLowerCase():void 0}constructor(){super(),this._$Ep=void 0,this.isUpdatePending=!1,this.hasUpdated=!1,this._$Em=null,this._$Ev()}_$Ev(){this._$ES=new Promise(t=>this.enableUpdating=t),this._$AL=new Map,this._$E_(),this.requestUpdate(),this.constructor.l?.forEach(t=>t(this))}addController(t){(this._$EO??=new Set).add(t),this.renderRoot!==void 0&&this.isConnected&&t.hostConnected?.()}removeController(t){this._$EO?.delete(t)}_$E_(){let t=new Map,e=this.constructor.elementProperties;for(let s of e.keys())this.hasOwnProperty(s)&&(t.set(s,this[s]),delete this[s]);t.size>0&&(this._$Ep=t)}createRenderRoot(){let t=this.shadowRoot??this.attachShadow(this.constructor.shadowRootOptions);return yt(t,this.constructor.elementStyles),t}connectedCallback(){this.renderRoot??=this.createRenderRoot(),this.enableUpdating(!0),this._$EO?.forEach(t=>t.hostConnected?.())}enableUpdating(t){}disconnectedCallback(){this._$EO?.forEach(t=>t.hostDisconnected?.())}attributeChangedCallback(t,e,s){this._$AK(t,s)}_$ET(t,e){let s=this.constructor.elementProperties.get(t),i=this.constructor._$Eu(t,s);if(i!==void 0&&s.reflect===!0){let n=(s.converter?.toAttribute!==void 0?s.converter:st).toAttribute(e,s.type);this._$Em=t,n==null?this.removeAttribute(i):this.setAttribute(i,n),this._$Em=null}}_$AK(t,e){let s=this.constructor,i=s._$Eh.get(t);if(i!==void 0&&this._$Em!==i){let n=s.getPropertyOptions(i),o=typeof n.converter=="function"?{fromAttribute:n.converter}:n.converter?.fromAttribute!==void 0?n.converter:st;this._$Em=i;let d=o.fromAttribute(e,n.type);this[i]=d??this._$Ej?.get(i)??d,this._$Em=null}}requestUpdate(t,e,s,i=!1,n){if(t!==void 0){let o=this.constructor;if(i===!1&&(n=this[t]),s??=o.getPropertyOptions(t),!((s.hasChanged??Ct)(n,e)||s.useDefault&&s.reflect&&n===this._$Ej?.get(t)&&!this.hasAttribute(o._$Eu(t,s))))return;this.C(t,e,s)}this.isUpdatePending===!1&&(this._$ES=this._$EP())}C(t,e,{useDefault:s,reflect:i,wrapped:n},o){s&&!(this._$Ej??=new Map).has(t)&&(this._$Ej.set(t,o??e??this[t]),n!==!0||o!==void 0)||(this._$AL.has(t)||(this.hasUpdated||s||(e=void 0),this._$AL.set(t,e)),i===!0&&this._$Em!==t&&(this._$Eq??=new Set).add(t))}async _$EP(){this.isUpdatePending=!0;try{await this._$ES}catch(e){Promise.reject(e)}let t=this.scheduleUpdate();return t!=null&&await t,!this.isUpdatePending}scheduleUpdate(){return this.performUpdate()}performUpdate(){if(!this.isUpdatePending)return;if(!this.hasUpdated){if(this.renderRoot??=this.createRenderRoot(),this._$Ep){for(let[i,n]of this._$Ep)this[i]=n;this._$Ep=void 0}let s=this.constructor.elementProperties;if(s.size>0)for(let[i,n]of s){let{wrapped:o}=n,d=this[i];o!==!0||this._$AL.has(i)||d===void 0||this.C(i,void 0,n,d)}}let t=!1,e=this._$AL;try{t=this.shouldUpdate(e),t?(this.willUpdate(e),this._$EO?.forEach(s=>s.hostUpdate?.()),this.update(e)):this._$EM()}catch(s){throw t=!1,this._$EM(),s}t&&this._$AE(e)}willUpdate(t){}_$AE(t){this._$EO?.forEach(e=>e.hostUpdated?.()),this.hasUpdated||(this.hasUpdated=!0,this.firstUpdated(t)),this.updated(t)}_$EM(){this._$AL=new Map,this.isUpdatePending=!1}get updateComplete(){return this.getUpdateComplete()}getUpdateComplete(){return this._$ES}shouldUpdate(t){return!0}update(t){this._$Eq&&=this._$Eq.forEach(e=>this._$ET(e,this[e])),this._$EM()}updated(t){}firstUpdated(t){}};$.elementStyles=[],$.shadowRootOptions={mode:"open"},$[D("elementProperties")]=new Map,$[D("finalized")]=new Map,oe?.({ReactiveElement:$}),(I.reactiveElementVersions??=[]).push("2.1.2");var ct=globalThis,At=r=>r,F=ct.trustedTypes,St=F?F.createPolicy("lit-html",{createHTML:r=>r}):void 0,Mt="$lit$",y=`lit$${Math.random().toFixed(9).slice(2)}$`,Rt="?"+y,ae=`<${Rt}>`,A=document,M=()=>A.createComment(""),R=r=>r===null||typeof r!="object"&&typeof r!="function",dt=Array.isArray,le=r=>dt(r)||typeof r?.[Symbol.iterator]=="function",it=`[ 	
\f\r]`,P=/<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g,kt=/-->/g,Et=/>/g,w=RegExp(`>|${it}(?:([^\\s"'>=/]+)(${it}*=${it}*(?:[^ 	
\f\r"'\`<>=]|("|')|))|$)`,"g"),Tt=/'/g,Dt=/"/g,Ut=/^(?:script|style|textarea|title)$/i,pt=r=>(t,...e)=>({_$litType$:r,strings:t,values:e}),a=pt(1),xe=pt(2),ye=pt(3),S=Symbol.for("lit-noChange"),l=Symbol.for("lit-nothing"),Pt=new WeakMap,C=A.createTreeWalker(A,129);function Ht(r,t){if(!dt(r)||!r.hasOwnProperty("raw"))throw Error("invalid template strings array");return St!==void 0?St.createHTML(t):t}var ce=(r,t)=>{let e=r.length-1,s=[],i,n=t===2?"<svg>":t===3?"<math>":"",o=P;for(let d=0;d<e;d++){let c=r[d],h,m,u=-1,_=0;for(;_<c.length&&(o.lastIndex=_,m=o.exec(c),m!==null);)_=o.lastIndex,o===P?m[1]==="!--"?o=kt:m[1]!==void 0?o=Et:m[2]!==void 0?(Ut.test(m[2])&&(i=RegExp("</"+m[2],"g")),o=w):m[3]!==void 0&&(o=w):o===w?m[0]===">"?(o=i??P,u=-1):m[1]===void 0?u=-2:(u=o.lastIndex-m[2].length,h=m[1],o=m[3]===void 0?w:m[3]==='"'?Dt:Tt):o===Dt||o===Tt?o=w:o===kt||o===Et?o=P:(o=w,i=void 0);let x=o===w&&r[d+1].startsWith("/>")?" ":"";n+=o===P?c+ae:u>=0?(s.push(h),c.slice(0,u)+Mt+c.slice(u)+y+x):c+y+(u===-2?d:x)}return[Ht(r,n+(r[e]||"<?>")+(t===2?"</svg>":t===3?"</math>":"")),s]},U=class r{constructor({strings:t,_$litType$:e},s){let i;this.parts=[];let n=0,o=0,d=t.length-1,c=this.parts,[h,m]=ce(t,e);if(this.el=r.createElement(h,s),C.currentNode=this.el.content,e===2||e===3){let u=this.el.content.firstChild;u.replaceWith(...u.childNodes)}for(;(i=C.nextNode())!==null&&c.length<d;){if(i.nodeType===1){if(i.hasAttributes())for(let u of i.getAttributeNames())if(u.endsWith(Mt)){let _=m[o++],x=i.getAttribute(u).split(y),O=/([.?@])?(.*)/.exec(_);c.push({type:1,index:n,name:O[2],strings:x,ctor:O[1]==="."?nt:O[1]==="?"?ot:O[1]==="@"?at:E}),i.removeAttribute(u)}else u.startsWith(y)&&(c.push({type:6,index:n}),i.removeAttribute(u));if(Ut.test(i.tagName)){let u=i.textContent.split(y),_=u.length-1;if(_>0){i.textContent=F?F.emptyScript:"";for(let x=0;x<_;x++)i.append(u[x],M()),C.nextNode(),c.push({type:2,index:++n});i.append(u[_],M())}}}else if(i.nodeType===8)if(i.data===Rt)c.push({type:2,index:n});else{let u=-1;for(;(u=i.data.indexOf(y,u+1))!==-1;)c.push({type:7,index:n}),u+=y.length-1}n++}}static createElement(t,e){let s=A.createElement("template");return s.innerHTML=t,s}};function k(r,t,e=r,s){if(t===S)return t;let i=s!==void 0?e._$Co?.[s]:e._$Cl,n=R(t)?void 0:t._$litDirective$;return i?.constructor!==n&&(i?._$AO?.(!1),n===void 0?i=void 0:(i=new n(r),i._$AT(r,e,s)),s!==void 0?(e._$Co??=[])[s]=i:e._$Cl=i),i!==void 0&&(t=k(r,i._$AS(r,t.values),i,s)),t}var rt=class{constructor(t,e){this._$AV=[],this._$AN=void 0,this._$AD=t,this._$AM=e}get parentNode(){return this._$AM.parentNode}get _$AU(){return this._$AM._$AU}u(t){let{el:{content:e},parts:s}=this._$AD,i=(t?.creationScope??A).importNode(e,!0);C.currentNode=i;let n=C.nextNode(),o=0,d=0,c=s[0];for(;c!==void 0;){if(o===c.index){let h;c.type===2?h=new H(n,n.nextSibling,this,t):c.type===1?h=new c.ctor(n,c.name,c.strings,this,t):c.type===6&&(h=new lt(n,this,t)),this._$AV.push(h),c=s[++d]}o!==c?.index&&(n=C.nextNode(),o++)}return C.currentNode=A,i}p(t){let e=0;for(let s of this._$AV)s!==void 0&&(s.strings!==void 0?(s._$AI(t,s,e),e+=s.strings.length-2):s._$AI(t[e])),e++}},H=class r{get _$AU(){return this._$AM?._$AU??this._$Cv}constructor(t,e,s,i){this.type=2,this._$AH=l,this._$AN=void 0,this._$AA=t,this._$AB=e,this._$AM=s,this.options=i,this._$Cv=i?.isConnected??!0}get parentNode(){let t=this._$AA.parentNode,e=this._$AM;return e!==void 0&&t?.nodeType===11&&(t=e.parentNode),t}get startNode(){return this._$AA}get endNode(){return this._$AB}_$AI(t,e=this){t=k(this,t,e),R(t)?t===l||t==null||t===""?(this._$AH!==l&&this._$AR(),this._$AH=l):t!==this._$AH&&t!==S&&this._(t):t._$litType$!==void 0?this.$(t):t.nodeType!==void 0?this.T(t):le(t)?this.k(t):this._(t)}O(t){return this._$AA.parentNode.insertBefore(t,this._$AB)}T(t){this._$AH!==t&&(this._$AR(),this._$AH=this.O(t))}_(t){this._$AH!==l&&R(this._$AH)?this._$AA.nextSibling.data=t:this.T(A.createTextNode(t)),this._$AH=t}$(t){let{values:e,_$litType$:s}=t,i=typeof s=="number"?this._$AC(t):(s.el===void 0&&(s.el=U.createElement(Ht(s.h,s.h[0]),this.options)),s);if(this._$AH?._$AD===i)this._$AH.p(e);else{let n=new rt(i,this),o=n.u(this.options);n.p(e),this.T(o),this._$AH=n}}_$AC(t){let e=Pt.get(t.strings);return e===void 0&&Pt.set(t.strings,e=new U(t)),e}k(t){dt(this._$AH)||(this._$AH=[],this._$AR());let e=this._$AH,s,i=0;for(let n of t)i===e.length?e.push(s=new r(this.O(M()),this.O(M()),this,this.options)):s=e[i],s._$AI(n),i++;i<e.length&&(this._$AR(s&&s._$AB.nextSibling,i),e.length=i)}_$AR(t=this._$AA.nextSibling,e){for(this._$AP?.(!1,!0,e);t!==this._$AB;){let s=At(t).nextSibling;At(t).remove(),t=s}}setConnected(t){this._$AM===void 0&&(this._$Cv=t,this._$AP?.(t))}},E=class{get tagName(){return this.element.tagName}get _$AU(){return this._$AM._$AU}constructor(t,e,s,i,n){this.type=1,this._$AH=l,this._$AN=void 0,this.element=t,this.name=e,this._$AM=i,this.options=n,s.length>2||s[0]!==""||s[1]!==""?(this._$AH=Array(s.length-1).fill(new String),this.strings=s):this._$AH=l}_$AI(t,e=this,s,i){let n=this.strings,o=!1;if(n===void 0)t=k(this,t,e,0),o=!R(t)||t!==this._$AH&&t!==S,o&&(this._$AH=t);else{let d=t,c,h;for(t=n[0],c=0;c<n.length-1;c++)h=k(this,d[s+c],e,c),h===S&&(h=this._$AH[c]),o||=!R(h)||h!==this._$AH[c],h===l?t=l:t!==l&&(t+=(h??"")+n[c+1]),this._$AH[c]=h}o&&!i&&this.j(t)}j(t){t===l?this.element.removeAttribute(this.name):this.element.setAttribute(this.name,t??"")}},nt=class extends E{constructor(){super(...arguments),this.type=3}j(t){this.element[this.name]=t===l?void 0:t}},ot=class extends E{constructor(){super(...arguments),this.type=4}j(t){this.element.toggleAttribute(this.name,!!t&&t!==l)}},at=class extends E{constructor(t,e,s,i,n){super(t,e,s,i,n),this.type=5}_$AI(t,e=this){if((t=k(this,t,e,0)??l)===S)return;let s=this._$AH,i=t===l&&s!==l||t.capture!==s.capture||t.once!==s.once||t.passive!==s.passive,n=t!==l&&(s===l||i);i&&this.element.removeEventListener(this.name,this,s),n&&this.element.addEventListener(this.name,this,t),this._$AH=t}handleEvent(t){typeof this._$AH=="function"?this._$AH.call(this.options?.host??this.element,t):this._$AH.handleEvent(t)}},lt=class{constructor(t,e,s){this.element=t,this.type=6,this._$AN=void 0,this._$AM=e,this.options=s}get _$AU(){return this._$AM._$AU}_$AI(t){k(this,t)}};var de=ct.litHtmlPolyfillSupport;de?.(U,H),(ct.litHtmlVersions??=[]).push("3.3.3");var zt=(r,t,e)=>{let s=e?.renderBefore??t,i=s._$litPart$;if(i===void 0){let n=e?.renderBefore??null;s._$litPart$=i=new H(t.insertBefore(M(),n),n,void 0,e??{})}return i._$AI(r),i};var ht=globalThis,g=class extends ${constructor(){super(...arguments),this.renderOptions={host:this},this._$Do=void 0}createRenderRoot(){let t=super.createRenderRoot();return this.renderOptions.renderBefore??=t.firstChild,t}update(t){let e=this.render();this.hasUpdated||(this.renderOptions.isConnected=this.isConnected),super.update(t),this._$Do=zt(e,this.renderRoot,this.renderOptions)}connectedCallback(){super.connectedCallback(),this._$Do?.setConnected(!0)}disconnectedCallback(){super.disconnectedCallback(),this._$Do?.setConnected(!1)}render(){return S}};g._$litElement$=!0,g.finalized=!0,ht.litElementHydrateSupport?.({LitElement:g});var pe=ht.litElementPolyfillSupport;pe?.({LitElement:g});(ht.litElementVersions??=[]).push("4.2.2");var ut=new Map;function j(r){return r.locale?.language??r.language??"en"}function mt(r){r.retry&&clearTimeout(r.retry),r.retry=void 0;let t=r.hass.connection.subscribeMessage(e=>{r.data=e;for(let s of r.listeners)s(e)},{type:"soil_mate/cards/subscribe",language:r.language},{resubscribe:!1});r.stop=t,t.catch(()=>{r.stop===t&&(r.stop=void 0,r.listeners.size&&(r.retry=setTimeout(()=>mt(r),1e4)))})}function Nt(r){let t=r.stop;r.stop=void 0,t?.then(e=>e()).catch(()=>{})}function V(r,t){let e=j(r),s=ut.get(e);if(!s){let n={language:e,hass:r,listeners:new Set,onReady:()=>{Nt(n),mt(n)}};r.connection.addEventListener?.("ready",n.onReady),ut.set(e,n),s=n}let i=s;return i.hass=r,i.timer&&(clearTimeout(i.timer),i.timer=void 0),i.listeners.add(t),i.data&&t(i.data),!i.stop&&!i.retry&&mt(i),()=>{i.listeners.delete(t),!i.listeners.size&&(i.timer=setTimeout(()=>{i.listeners.size||(i.retry&&clearTimeout(i.retry),i.retry=void 0,Nt(i),i.hass.connection.removeEventListener?.("ready",i.onReady),ut.delete(e))},5e3))}}async function Ot(r,t,e){return(await r.callWS({type:"soil_mate/cards/action",key:t,action:e})).done}var gt=[{name:"area",selector:{area:{multiple:!0}}},{name:"plants",selector:{device:{integration:"soil_mate",multiple:!0}}}],Lt={"custom:soil-mate-tasks-card":()=>[{name:"title",selector:{text:{}}},...gt,{name:"show_why",default:!0,selector:{boolean:{}}},{name:"max_items",selector:{number:{min:0,max:50,mode:"box"}}}],"custom:soil-mate-upcoming-card":()=>[{name:"title",selector:{text:{}}},...gt,{name:"days",default:7,selector:{number:{min:1,max:14,mode:"slider"}}}],"custom:soil-mate-plants-card":()=>[{name:"title",selector:{text:{}}},...gt,{name:"columns",selector:{number:{min:0,max:6,mode:"box"}}},{name:"hide_photo",selector:{boolean:{}}}],"custom:soil-mate-plant-card":r=>[{name:"plant",required:!0,selector:{device:{integration:"soil_mate"}}},{name:"display",selector:{select:{mode:"list",options:[{value:"full",label:r.display_full??"Full"},{value:"compact",label:r.display_compact??"Compact"}]}}},{name:"show_bars",default:!0,selector:{boolean:{}}},{name:"show_facts",default:!0,selector:{boolean:{}}},{name:"show_tasks",default:!0,selector:{boolean:{}}},{name:"hide_photo",selector:{boolean:{}}},{name:"hide_species",selector:{boolean:{}}}]},W=class extends g{static{this.properties={hass:{attribute:!1},_config:{state:!0},_data:{state:!0}}}setConfig(t){this._config=t}disconnectedCallback(){super.disconnectedCallback(),this._stop?.(),this._stop=void 0}updated(){!this._stop&&this.hass&&(this._stop=V(this.hass,t=>this._data=t))}render(){if(!this.hass||!this._config)return a``;let t=this._data?.texts??{},e=(Lt[String(this._config.type)]??Lt["custom:soil-mate-tasks-card"])(t),s=Object.fromEntries(e.map(i=>[i.name,this._config[i.name]??i.default]));return a`<ha-form
      .hass=${this.hass}
      .data=${{...this._config,...s}}
      .schema=${e}
      .computeLabel=${i=>t[`editor_${i.name}`]??i.name}
      @value-changed=${this._changed}
    ></ha-form>`}_changed(t){t.stopPropagation();let e={type:this._config?.type};for(let[s,i]of Object.entries(t.detail.value))s==="type"||i===""||i===void 0||Array.isArray(i)&&!i.length||(e[s]=i);this._config=e,this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:e},bubbles:!0,composed:!0}))}};function Bt(r){return r?Array.isArray(r)?r.filter(Boolean):[r]:[]}function ft(r,t,e){let s=Bt(r.area),i=Bt(r.plants);return!(s.length&&!t.some(n=>n!==null&&s.includes(n))||i.length&&!e.some(n=>n!==null&&i.includes(n)))}function It(r,t){return(r.plants??[]).filter(e=>ft(t,[e.area_id],[e.device_id]))}function Ft(r,t){return(r.tasks??[]).filter(e=>ft(t,e.area_ids,e.device_ids))}function jt(r,t,e){let s=he(r.today??q(),e);return(r.upcoming??[]).filter(i=>i.date<=s&&ft(t,i.area_ids,i.device_ids))}function p(r,t,e={}){return(r?.texts[t]??t).replace(/\{(\w+)\}/g,(i,n)=>n in e?String(e[n]):i)}function Vt(r,t){let e=new Intl.PluralRules(r.language).select(t);return p(r,e==="one"?"tasks_one":e==="few"?"tasks_few":"tasks_many",{count:t})}function q(){return _t(new Date)}function _t(r){let t=e=>String(e).padStart(2,"0");return`${r.getFullYear()}-${t(r.getMonth()+1)}-${t(r.getDate())}`}function he(r,t){let[e,s,i]=r.split("-").map(Number);return _t(new Date(e,s-1,i+t))}function vt(r,t){let[e,s,i]=r.split("-").map(Number),[n,o,d]=t.split("-").map(Number);return Math.round((Date.UTC(n,o-1,d)-Date.UTC(e,s-1,i))/864e5)}function Wt(r,t){let e=new Intl.RelativeTimeFormat(r,{numeric:"auto"});return Math.abs(t)>=60?e.format(Math.round(t/30.44),"month"):e.format(t,"day")}function K(r,t){return Wt(r.language,Math.max(0,vt(r.today??q(),t)))}function qt(r,t){let e=_t(new Date(t));return Wt(r.language,-Math.max(0,vt(e,r.today??q())))}function Kt(r,t){let e=vt(r.today??q(),t),[s,i,n]=t.split("-").map(Number),o=e===1?new Intl.RelativeTimeFormat(r.language,{numeric:"auto"}).format(1,"day"):new Intl.DateTimeFormat(r.language,{weekday:"long",day:"numeric",month:"long"}).format(new Date(s,i-1,n));return o.charAt(0).toLocaleUpperCase(r.language)+o.slice(1)}function z(r,t){return t.next?p(r,t.next.kind==="check"?"check_next":"water_next",{when:K(r,t.next.date)}):null}function Yt(r,t){return t.threshold===null||!t.threshold_kind?null:p(r,`threshold_${t.threshold_kind}`,{threshold:t.threshold})}function Jt(r){let t=new Map;for(let e of r){let s=t.get(e.date)??[];s.push(e),t.set(e.date,s)}return[...t.entries()]}function Y(r,t=null){return t==="wet_too_long"?"mdi:water-alert":ue[r]??"mdi:checkbox-marked-circle-outline"}var ue={water:"mdi:water",check_soil:"mdi:gesture-tap",fertilize:"mdi:bottle-tonic-outline",mist:"mdi:spray",clean:"mdi:leaf",repot:"mdi:pot-mix",prune:"mdi:content-cut",rotate:"mdi:rotate-right",custom:"mdi:checkbox-marked-circle-outline",air:"mdi:water-percent-alert",temperature:"mdi:thermometer-alert",check_pests:"mdi:bug-outline"};function N(r,t,e){return e<=t?0:Math.min(100,Math.max(0,(r-t)/(e-t)*100))}function Zt(r){if(r===void 0)return null;let t=Number.parseFloat(r);return Number.isFinite(t)?t:null}function Gt(r,t){return new Intl.NumberFormat(r,{maximumFractionDigits:1}).format(t)}var me=2e3,f=class extends g{constructor(){super(...arguments);this._open=new Set;this._saved=new Map;this._shown=[]}static{this.properties={hass:{attribute:!1},_config:{state:!0},_data:{state:!0},_open:{state:!0},_saved:{state:!0}}}setConfig(e){this._config={...e}}connectedCallback(){super.connectedCallback(),this._listen()}disconnectedCallback(){super.disconnectedCallback(),this._stop?.(),this._stop=void 0}updated(e){!e.has("hass")||!this.hass||(this._stop&&j(this.hass)!==this._language&&(this._stop(),this._stop=void 0),this._listen())}_listen(){this._stop||!this.hass||!this.isConnected||(this._language=j(this.hass),this._stop=V(this.hass,e=>{this._data=e}))}moreInfo(e){e&&this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:e},bubbles:!0,composed:!0}))}message(e){return a`<ha-card><div class="message">${p(this._data,e)}</div></ha-card>`}withSaved(e){let s=new Map(e.map(n=>[n.key,n])),i=[];for(let n of this._shown)s.has(n.key)?i.push(s.get(n.key)):this._saved.has(n.key)&&i.push(n);for(let n of e)i.includes(n)||i.push(n);return this._shown=i,i}renderTask(e,s,i=!0){let n=this._data,o=this._saved.get(e.key);if(o)return a`<div class="task saved ${o.outcome}">
        <ha-icon icon=${o.outcome==="failed"?"mdi:alert-circle-outline":"mdi:check"}></ha-icon>
        <span>${p(n,o.outcome==="saved"?"saved":o.outcome==="gone"?"already_done":"not_saved",{button:o.label,target:o.target})}</span>
      </div>`;let d=this._open.has(e.key),c=[i?e.why:null,s?e.where:null].filter(Boolean).join(" \xB7 ");return a`<div class="task ${e.level}">
      <div class="icon"><ha-icon .icon=${Y(e.type,e.reason)}></ha-icon></div>
      <div class="what">
        <div class="action">${s?`${e.action}: ${e.target}`:e.action}</div>
        ${c?a`<div class="meta">${c}</div>`:l}
      </div>
      ${e.description?a`<button
            class="more"
            aria-expanded=${d?"true":"false"}
            title=${p(n,"details")}
            aria-label=${p(n,"details")}
            @click=${()=>this._toggle(e.key)}
          >
            <ha-icon icon="mdi:chevron-down"></ha-icon>
          </button>`:a`<span></span>`}
      ${d&&e.description?a`<div class="details">${e.description}</div>`:l}
      <div class="buttons">
        ${e.buttons.map(h=>a`<button class="btn ${h.primary?"primary":"secondary"}" @click=${()=>this._press(e,h)}>
              ${h.primary?a`<ha-icon icon="mdi:check"></ha-icon>`:l}${h.label}
            </button>`)}
      </div>
    </div>`}_toggle(e){let s=new Set(this._open);s.has(e)?s.delete(e):s.add(e),this._open=s}async _press(e,s){if(!this.hass)return;let i=n=>{let o=new Map(this._saved);o.set(e.key,{outcome:n,label:s.label,target:e.target}),this._saved=o};i("saved");try{i(await Ot(this.hass,e.key,s.action)?"saved":"gone")}catch{i("failed")}finally{setTimeout(()=>{let n=new Map(this._saved);n.delete(e.key),this._saved=n},me)}}},b=v`
  :host {
    --sm-critical: var(--error-color, #db4437);
    --sm-warning: var(--warning-color, #ffa600);
    --sm-info: var(--info-color, #039be5);
    --sm-ok: var(--success-color, #43a047);
    --sm-muted: var(--secondary-text-color, #727272);
    --sm-line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --sm-soft: var(--secondary-background-color, #f2f2f2);
  }
  ha-card {
    overflow: hidden;
  }
  .header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    padding: 12px 16px 4px;
  }
  .header h2 {
    margin: 0;
    font-size: var(--ha-card-header-font-size, 20px);
    font-weight: 400;
  }
  .count,
  .muted {
    color: var(--sm-muted);
    font-size: 13px;
  }
  .message,
  .empty {
    padding: 12px 16px 16px;
    color: var(--sm-muted);
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .empty ha-icon {
    color: var(--sm-ok);
  }
  .task {
    display: grid;
    grid-template-columns: 36px minmax(0, 1fr) auto;
    gap: 2px 12px;
    padding: 10px 16px;
    border-top: 1px solid var(--sm-line);
    align-items: center;
  }
  .task:first-child {
    border-top: 0;
  }
  .task.saved {
    display: flex;
    gap: 8px;
    color: var(--sm-ok);
    font-weight: 500;
  }
  .task.saved.failed {
    color: var(--sm-critical);
  }
  .icon {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    --mdc-icon-size: 20px;
  }
  .critical .icon {
    color: var(--sm-critical);
    background: color-mix(in srgb, var(--sm-critical) 14%, transparent);
  }
  .warning .icon {
    color: var(--sm-warning);
    background: color-mix(in srgb, var(--sm-warning) 16%, transparent);
  }
  .info .icon {
    color: var(--sm-info);
    background: color-mix(in srgb, var(--sm-info) 14%, transparent);
  }
  .what {
    min-width: 0;
  }
  .action {
    font-weight: 500;
  }
  .meta {
    color: var(--sm-muted);
    font-size: 13px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .more {
    border: 0;
    background: none;
    color: var(--sm-muted);
    width: 36px;
    height: 36px;
    border-radius: 50%;
    cursor: pointer;
    display: grid;
    place-items: center;
  }
  .more:hover {
    background: var(--sm-soft);
  }
  .more ha-icon {
    transition: transform 0.15s;
  }
  .more[aria-expanded="true"] ha-icon {
    transform: rotate(180deg);
  }
  .details {
    grid-column: 2 / 4;
    background: var(--sm-soft);
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    margin-top: 4px;
  }
  .buttons {
    grid-column: 2 / 4;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding-top: 6px;
  }
  .btn {
    border: 1px solid var(--primary-color);
    border-radius: 18px;
    padding: 5px 14px;
    font: inherit;
    font-weight: 500;
    cursor: pointer;
    display: inline-flex;
    gap: 6px;
    align-items: center;
    --mdc-icon-size: 16px;
  }
  .btn.primary {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
  }
  .btn.secondary {
    background: transparent;
    color: var(--primary-color);
  }
  .chip {
    display: inline-block;
    border-radius: 10px;
    padding: 1px 8px;
    font-size: 12px;
    font-weight: 500;
    color: var(--sm-muted);
    background: var(--sm-soft);
  }
  .chip.critical {
    color: var(--sm-critical);
    background: color-mix(in srgb, var(--sm-critical) 14%, transparent);
  }
  .chip.warning {
    color: var(--sm-warning);
    background: color-mix(in srgb, var(--sm-warning) 16%, transparent);
  }
  .chip.info {
    color: var(--sm-info);
    background: color-mix(in srgb, var(--sm-info) 14%, transparent);
  }
  .chip.ok {
    color: var(--sm-ok);
    background: color-mix(in srgb, var(--sm-ok) 14%, transparent);
  }
  .photo {
    background: var(--sm-soft) center / cover no-repeat;
    display: grid;
    place-items: center;
    color: var(--sm-muted);
  }
`;var J=class extends f{static{this.styles=[b,v`
      .head {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr);
        gap: 14px;
        padding: 16px 16px 8px;
        align-items: center;
        cursor: pointer;
      }
      .photo {
        width: 88px;
        height: 88px;
        border-radius: 12px;
        --mdc-icon-size: 40px;
      }
      .compact .photo {
        width: 56px;
        height: 56px;
        --mdc-icon-size: 28px;
      }
      .name {
        font-size: 18px;
      }
      .species {
        color: var(--sm-muted);
        font-style: italic;
        font-size: 13px;
      }
      .head .chip {
        margin-top: 6px;
      }
      .bars {
        display: grid;
        gap: 10px;
        padding: 6px 16px 8px;
      }
      .bar-row {
        display: grid;
        grid-template-columns: 22px minmax(0, 1fr) 64px;
        gap: 4px 10px;
        align-items: center;
        cursor: pointer;
        --mdc-icon-size: 20px;
      }
      .bar-row ha-icon {
        color: var(--sm-muted);
      }
      .bar {
        height: 8px;
        border-radius: 4px;
        background: var(--sm-soft);
        position: relative;
      }
      .fill,
      .range {
        position: absolute;
        top: 0;
        bottom: 0;
        border-radius: 4px;
      }
      .range {
        background: color-mix(in srgb, var(--sm-ok) 22%, transparent);
      }
      .mark {
        position: absolute;
        top: -4px;
        bottom: -4px;
        width: 2px;
        background: var(--primary-text-color);
        opacity: 0.55;
      }
      .dot {
        position: absolute;
        top: -3px;
        width: 14px;
        height: 14px;
        margin-left: -7px;
        border-radius: 50%;
        border: 2px solid var(--card-background-color, #fff);
        box-sizing: border-box;
      }
      .value {
        text-align: right;
        font-variant-numeric: tabular-nums;
      }
      .note {
        grid-column: 2 / 4;
        color: var(--sm-muted);
        font-size: 12px;
      }
      .facts {
        display: flex;
        flex-wrap: wrap;
        gap: 4px 14px;
        padding: 4px 16px 12px;
        color: var(--sm-muted);
        font-size: 13px;
      }
      .facts b {
        color: var(--primary-text-color);
        font-weight: 500;
      }
      .tasks {
        border-top: 1px solid var(--sm-line);
      }
    `]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(t){return{type:"custom:soil-mate-plant-card"}}getCardSize(){return this._config?.display==="compact"?3:6}_plant(){let t=this._config?.plant;return this._data?.plants?.find(e=>e.device_id===t||e.id===t)}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message("not_set_up");if(!e.plant)return this.message("choose_plant");let s=this._plant();if(!s)return this.message("plant_missing");let i=e.display==="compact",n=e.show_tasks===!1?[]:(t.tasks??[]).filter(d=>d.plant_ids.includes(s.id)),o=this.withSaved(n);return a`<ha-card class=${i?"compact":""}>
      <div class="head" @click=${()=>this.moreInfo(s.status_entity)}>
        ${e.hide_photo?a`<span></span>`:s.photo?a`<div class="photo" style="background-image: url('${s.photo.url}')"></div>`:a`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`}
        <div>
          <div class="name">${e.name||s.name}</div>
          ${i||e.hide_species||!s.species?l:a`<div class="species">${s.species}</div>`}
          <span class="chip ${s.level}">${s.status_label}</span>
        </div>
      </div>
      ${e.show_bars===!1?l:this._bars(s,i)}
      ${i||e.show_facts===!1?l:this._facts(s)}
      ${o.length?a`<div class="tasks">${o.map(d=>this.renderTask(d,!1))}</div>`:l}
    </ha-card>`}_bars(t,e){let s=this._data,i=[];if(t.moisture!==null){let n=t.level==="critical"?"--sm-critical":t.level==="warning"?"--sm-warning":"--sm-info";i.push(this._row("mdi:water",p(s,"soil_moisture"),`${t.moisture}%`,a`<span class="fill" style="width: ${t.moisture}%; background: var(${n})"></span>
            ${t.threshold!==null?a`<span class="mark" style="left: ${t.threshold}%"></span>`:l}`,e?null:Yt(s,t),t.status_entity))}if(!e)for(let n of t.bars)i.push(this._airBar(n));if(!i.length&&!t.has_sensor){let n=z(s,t);return a`<div class="facts">${p(s,"no_sensor")}${n?a` · <b>${n}</b>`:l}</div>`}return a`<div class="bars">${i}</div>`}_airBar(t){let e=this._data,s=Zt(this.hass?.states[t.entity_id]?.state),i=t.min??null,n=t.max??null;if(t.kind==="air_temperature"){let d=(i??15)-10,c=(n??30)+10,h=s!==null&&(i===null||s>=i)&&(n===null||s<=n);return this._row("mdi:thermometer",p(e,"air_temperature"),s===null?"\u2013":`${Gt(e.language,s)} \xB0C`,a`${i!==null&&n!==null?a`<span class="range" style="left: ${N(i,d,c)}%; width: ${N(n,d,c)-N(i,d,c)}%"></span>`:l}
        ${s!==null?a`<span class="dot" style="left: ${N(s,d,c)}%; background: var(${h?"--sm-ok":"--sm-warning"})"></span>`:l}`,i!==null&&n!==null?p(e,"range",{min:i,max:`${n} \xB0C`}):null,t.entity_id)}let o=s!==null&&(i===null||s>=i);return this._row("mdi:water-percent",p(e,"air_humidity"),s===null?"\u2013":`${Math.round(s)}%`,a`${i!==null?a`<span class="range" style="left: ${i}%; width: ${100-i}%"></span>`:l}
      ${s!==null?a`<span class="fill" style="width: ${Math.min(100,s)}%; background: var(${o?"--sm-ok":"--sm-warning"})"></span>`:l}`,i!==null?p(e,"range_from",{min:`${i}%`}):null,t.entity_id)}_row(t,e,s,i,n,o){return a`<div class="bar-row" title=${e} @click=${()=>this.moreInfo(o)}>
      <ha-icon .icon=${t}></ha-icon>
      <div class="bar">${i}</div>
      <span class="value">${s}</span>
      ${n?a`<span class="note">${n}</span>`:l}
    </div>`}_facts(t){let e=this._data,s=[];t.last_watered&&s.push([p(e,"last_watered"),qt(e,t.last_watered)]),t.next_fertilizing&&s.push([p(e,"fertilizer"),K(e,t.next_fertilizing)]),t.next_repotting&&s.push([p(e,"repotting"),K(e,t.next_repotting)]);let i=t.has_sensor?z(e,t):null;return!s.length&&!i?l:a`<div class="facts">
      ${i?a`<span><b>${i}</b></span>`:l}
      ${s.map(([n,o])=>a`<span>${n}: <b>${o}</b></span>`)}
    </div>`}};var Z=class extends f{static{this.styles=[b,v`
      .tiles {
        display: grid;
        grid-template-columns: repeat(var(--sm-columns, auto-fill), minmax(118px, 1fr));
        gap: 10px;
        padding: 4px 16px 12px;
      }
      .tile {
        border: 1px solid var(--sm-line);
        border-radius: 10px;
        overflow: hidden;
        background: none;
        color: inherit;
        font: inherit;
        text-align: left;
        padding: 0;
        cursor: pointer;
      }
      .tile:hover {
        border-color: var(--sm-muted);
      }
      .photo {
        aspect-ratio: 4 / 3;
        --mdc-icon-size: 32px;
      }
      .body {
        padding: 8px 10px 10px;
      }
      .name {
        font-weight: 500;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .chip {
        margin: 4px 0 2px;
        max-width: 100%;
        box-sizing: border-box;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .bar {
        height: 5px;
        border-radius: 3px;
        background: var(--sm-soft);
        position: relative;
        margin: 5px 0 3px;
      }
      .bar span {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 3px;
        background: var(--sm-info);
      }
      .bar i {
        position: absolute;
        top: -3px;
        bottom: -3px;
        width: 2px;
        background: var(--primary-text-color);
        opacity: 0.45;
      }
      .line {
        color: var(--sm-muted);
        font-size: 12px;
      }
      .footer {
        color: var(--sm-muted);
        font-size: 11px;
        padding: 0 16px 12px;
      }
    `]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-plants-card"}}getCardSize(){return 1+Math.ceil((this._data?.plants?.length??2)/3)*3}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message("not_set_up");let s=It(t,e),i=!e.hide_photo,n=e.columns?`--sm-columns: ${e.columns}`:"";return a`<ha-card>
      <div class="header"><h2>${e.title||p(t,"plants_title")}</h2></div>
      <div class="tiles" style=${n}>${s.map(o=>this._tile(o,i))}</div>
      ${i&&s.some(o=>o.photo)?a`<div class="footer">${p(t,"photos")}</div>`:l}
    </ha-card>`}_tile(t,e){let s=this._data,i=z(s,t);return a`<button class="tile" @click=${()=>this.moreInfo(t.status_entity)}>
      ${e?t.photo?a`<div class="photo" style="background-image: url('${t.photo.url}')"></div>`:a`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`:l}
      <div class="body">
        <div class="name">${t.name}</div>
        <span class="chip ${t.level}">${t.status_label}</span>
        ${t.moisture!==null?a`<div class="bar">
              <span style="width: ${t.moisture}%"></span>
              ${t.threshold!==null?a`<i style="left: ${t.threshold}%"></i>`:l}
            </div>`:l}
        <div class="line">
          ${[t.moisture!==null?`${t.moisture}%`:t.has_sensor?null:p(s,"no_sensor"),i].filter(Boolean).join(" \xB7 ")}
        </div>
      </div>
    </button>`}};var G=class extends f{static{this.styles=b}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-tasks-card"}}getCardSize(){return 1+(this._data?.tasks?.length??1)*2}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message(t.error==="not_set_up"?"not_set_up":t.error);let s=Ft(t,e),i=s.length;e.max_items&&(s=s.slice(0,e.max_items));let n=this.withSaved(s);return a`<ha-card>
      <div class="header">
        <h2>${e.title||p(t,"tasks_title")}</h2>
        ${i?a`<span class="count">${Vt(t,i)}</span>`:l}
      </div>
      ${n.length?a`<div>${n.map(o=>this.renderTask(o,!0,e.show_why!==!1))}</div>`:a`<div class="empty"><ha-icon icon="mdi:check-circle-outline"></ha-icon>${p(t,"nothing_to_do")}</div>`}
    </ha-card>`}};var Q=class extends f{static{this.styles=[b,v`
      .list {
        padding: 0 16px 12px;
      }
      .day {
        color: var(--sm-muted);
        font-size: 12px;
        font-weight: 500;
        padding: 8px 0 2px;
      }
      .row {
        display: flex;
        gap: 10px;
        align-items: center;
        padding: 4px 0;
      }
      .dot {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        display: grid;
        place-items: center;
        background: var(--sm-soft);
        color: var(--sm-muted);
        flex: none;
        --mdc-icon-size: 16px;
      }
      .where {
        margin-left: auto;
        color: var(--sm-muted);
        font-size: 12px;
        white-space: nowrap;
      }
    `]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-upcoming-card"}}getCardSize(){return 1+Math.min(8,this._data?.upcoming?.length??1)}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message("not_set_up");let s=Math.min(14,Math.max(1,e.days??7)),i=Jt(jt(t,e,s));return a`<ha-card>
      <div class="header"><h2>${e.title||p(t,"upcoming_title")}</h2></div>
      ${i.length?a`<div class="list">
            ${i.map(([n,o])=>a`<div class="day">${Kt(t,n)}</div>
                ${o.map(d=>a`<div class="row">
                    <span class="dot"><ha-icon .icon=${Y(d.type)}></ha-icon></span>
                    <span>${d.action}: ${d.target}</span>
                    ${d.where?a`<span class="where">${d.where}</span>`:""}
                  </div>`)}`)}
          </div>`:a`<div class="empty">${p(t,"nothing_coming")}</div>`}
    </ha-card>`}};var ge=[["soil-mate-tasks-card",G,"Soil Mate: tasks","What to do for the plants, with buttons."],["soil-mate-upcoming-card",Q,"Soil Mate: coming up","Care coming up in the next days."],["soil-mate-plants-card",Z,"Soil Mate: plants","Tiles with photo, status and moisture."],["soil-mate-plant-card",J,"Soil Mate: plant","One plant: status, bars and its tasks."]];function Qt(r,t){customElements.get(r)||customElements.define(r,t)}Qt("soil-mate-card-editor",W);var X=window;X.customCards=X.customCards??[];for(let[r,t,e,s]of ge)Qt(r,t),X.customCards.some(i=>i.type===r)||X.customCards.push({type:r,name:e,description:s,preview:!0,documentationURL:"https://github.com/rumil/soil-mate#cards"});
/*! Bundled license information:

@lit/reactive-element/css-tag.js:
  (**
   * @license
   * Copyright 2019 Google LLC
   * SPDX-License-Identifier: BSD-3-Clause
   *)

@lit/reactive-element/reactive-element.js:
lit-html/lit-html.js:
lit-element/lit-element.js:
  (**
   * @license
   * Copyright 2017 Google LLC
   * SPDX-License-Identifier: BSD-3-Clause
   *)

lit-html/is-server.js:
  (**
   * @license
   * Copyright 2022 Google LLC
   * SPDX-License-Identifier: BSD-3-Clause
   *)
*/
