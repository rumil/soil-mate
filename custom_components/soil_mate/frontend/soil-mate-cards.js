// Soil Mate cards. Source: cards/ in https://github.com/rumil/soil-mate (MIT).
var B=globalThis,F=B.ShadowRoot&&(B.ShadyCSS===void 0||B.ShadyCSS.nativeShadow)&&"adoptedStyleSheets"in Document.prototype&&"replace"in CSSStyleSheet.prototype,st=Symbol(),yt=new WeakMap,D=class{constructor(t,e,s){if(this._$cssResult$=!0,s!==st)throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");this.cssText=t,this.t=e}get styleSheet(){let t=this.o,e=this.t;if(F&&t===void 0){let s=e!==void 0&&e.length===1;s&&(t=yt.get(e)),t===void 0&&((this.o=t=new CSSStyleSheet).replaceSync(this.cssText),s&&yt.set(e,t))}return t}toString(){return this.cssText}},bt=r=>new D(typeof r=="string"?r:r+"",void 0,st),v=(r,...t)=>{let e=r.length===1?r[0]:t.reduce((s,i,o)=>s+(n=>{if(n._$cssResult$===!0)return n.cssText;if(typeof n=="number")return n;throw Error("Value passed to 'css' function must be a 'css' function result: "+n+". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.")})(i)+r[o+1],r[0]);return new D(e,r,st)},wt=(r,t)=>{if(F)r.adoptedStyleSheets=t.map(e=>e instanceof CSSStyleSheet?e:e.styleSheet);else for(let e of t){let s=document.createElement("style"),i=B.litNonce;i!==void 0&&s.setAttribute("nonce",i),s.textContent=e.cssText,r.appendChild(s)}},it=F?r=>r:r=>r instanceof CSSStyleSheet?(t=>{let e="";for(let s of t.cssRules)e+=s.cssText;return bt(e)})(r):r;var{is:se,defineProperty:ie,getOwnPropertyDescriptor:re,getOwnPropertyNames:oe,getOwnPropertySymbols:ne,getPrototypeOf:ae}=Object,I=globalThis,Ct=I.trustedTypes,le=Ct?Ct.emptyScript:"",ce=I.reactiveElementPolyfillSupport,P=(r,t)=>r,rt={toAttribute(r,t){switch(t){case Boolean:r=r?le:null;break;case Object:case Array:r=r==null?r:JSON.stringify(r)}return r},fromAttribute(r,t){let e=r;switch(t){case Boolean:e=r!==null;break;case Number:e=r===null?null:Number(r);break;case Object:case Array:try{e=JSON.parse(r)}catch{e=null}}return e}},St=(r,t)=>!se(r,t),kt={attribute:!0,type:String,converter:rt,reflect:!1,useDefault:!1,hasChanged:St};Symbol.metadata??=Symbol("metadata"),I.litPropertyMetadata??=new WeakMap;var x=class extends HTMLElement{static addInitializer(t){this._$Ei(),(this.l??=[]).push(t)}static get observedAttributes(){return this.finalize(),this._$Eh&&[...this._$Eh.keys()]}static createProperty(t,e=kt){if(e.state&&(e.attribute=!1),this._$Ei(),this.prototype.hasOwnProperty(t)&&((e=Object.create(e)).wrapped=!0),this.elementProperties.set(t,e),!e.noAccessor){let s=Symbol(),i=this.getPropertyDescriptor(t,s,e);i!==void 0&&ie(this.prototype,t,i)}}static getPropertyDescriptor(t,e,s){let{get:i,set:o}=re(this.prototype,t)??{get(){return this[e]},set(n){this[e]=n}};return{get:i,set(n){let c=i?.call(this);o?.call(this,n),this.requestUpdate(t,c,s)},configurable:!0,enumerable:!0}}static getPropertyOptions(t){return this.elementProperties.get(t)??kt}static _$Ei(){if(this.hasOwnProperty(P("elementProperties")))return;let t=ae(this);t.finalize(),t.l!==void 0&&(this.l=[...t.l]),this.elementProperties=new Map(t.elementProperties)}static finalize(){if(this.hasOwnProperty(P("finalized")))return;if(this.finalized=!0,this._$Ei(),this.hasOwnProperty(P("properties"))){let e=this.properties,s=[...oe(e),...ne(e)];for(let i of s)this.createProperty(i,e[i])}let t=this[Symbol.metadata];if(t!==null){let e=litPropertyMetadata.get(t);if(e!==void 0)for(let[s,i]of e)this.elementProperties.set(s,i)}this._$Eh=new Map;for(let[e,s]of this.elementProperties){let i=this._$Eu(e,s);i!==void 0&&this._$Eh.set(i,e)}this.elementStyles=this.finalizeStyles(this.styles)}static finalizeStyles(t){let e=[];if(Array.isArray(t)){let s=new Set(t.flat(1/0).reverse());for(let i of s)e.unshift(it(i))}else t!==void 0&&e.push(it(t));return e}static _$Eu(t,e){let s=e.attribute;return s===!1?void 0:typeof s=="string"?s:typeof t=="string"?t.toLowerCase():void 0}constructor(){super(),this._$Ep=void 0,this.isUpdatePending=!1,this.hasUpdated=!1,this._$Em=null,this._$Ev()}_$Ev(){this._$ES=new Promise(t=>this.enableUpdating=t),this._$AL=new Map,this._$E_(),this.requestUpdate(),this.constructor.l?.forEach(t=>t(this))}addController(t){(this._$EO??=new Set).add(t),this.renderRoot!==void 0&&this.isConnected&&t.hostConnected?.()}removeController(t){this._$EO?.delete(t)}_$E_(){let t=new Map,e=this.constructor.elementProperties;for(let s of e.keys())this.hasOwnProperty(s)&&(t.set(s,this[s]),delete this[s]);t.size>0&&(this._$Ep=t)}createRenderRoot(){let t=this.shadowRoot??this.attachShadow(this.constructor.shadowRootOptions);return wt(t,this.constructor.elementStyles),t}connectedCallback(){this.renderRoot??=this.createRenderRoot(),this.enableUpdating(!0),this._$EO?.forEach(t=>t.hostConnected?.())}enableUpdating(t){}disconnectedCallback(){this._$EO?.forEach(t=>t.hostDisconnected?.())}attributeChangedCallback(t,e,s){this._$AK(t,s)}_$ET(t,e){let s=this.constructor.elementProperties.get(t),i=this.constructor._$Eu(t,s);if(i!==void 0&&s.reflect===!0){let o=(s.converter?.toAttribute!==void 0?s.converter:rt).toAttribute(e,s.type);this._$Em=t,o==null?this.removeAttribute(i):this.setAttribute(i,o),this._$Em=null}}_$AK(t,e){let s=this.constructor,i=s._$Eh.get(t);if(i!==void 0&&this._$Em!==i){let o=s.getPropertyOptions(i),n=typeof o.converter=="function"?{fromAttribute:o.converter}:o.converter?.fromAttribute!==void 0?o.converter:rt;this._$Em=i;let c=n.fromAttribute(e,o.type);this[i]=c??this._$Ej?.get(i)??c,this._$Em=null}}requestUpdate(t,e,s,i=!1,o){if(t!==void 0){let n=this.constructor;if(i===!1&&(o=this[t]),s??=n.getPropertyOptions(t),!((s.hasChanged??St)(o,e)||s.useDefault&&s.reflect&&o===this._$Ej?.get(t)&&!this.hasAttribute(n._$Eu(t,s))))return;this.C(t,e,s)}this.isUpdatePending===!1&&(this._$ES=this._$EP())}C(t,e,{useDefault:s,reflect:i,wrapped:o},n){s&&!(this._$Ej??=new Map).has(t)&&(this._$Ej.set(t,n??e??this[t]),o!==!0||n!==void 0)||(this._$AL.has(t)||(this.hasUpdated||s||(e=void 0),this._$AL.set(t,e)),i===!0&&this._$Em!==t&&(this._$Eq??=new Set).add(t))}async _$EP(){this.isUpdatePending=!0;try{await this._$ES}catch(e){Promise.reject(e)}let t=this.scheduleUpdate();return t!=null&&await t,!this.isUpdatePending}scheduleUpdate(){return this.performUpdate()}performUpdate(){if(!this.isUpdatePending)return;if(!this.hasUpdated){if(this.renderRoot??=this.createRenderRoot(),this._$Ep){for(let[i,o]of this._$Ep)this[i]=o;this._$Ep=void 0}let s=this.constructor.elementProperties;if(s.size>0)for(let[i,o]of s){let{wrapped:n}=o,c=this[i];n!==!0||this._$AL.has(i)||c===void 0||this.C(i,void 0,o,c)}}let t=!1,e=this._$AL;try{t=this.shouldUpdate(e),t?(this.willUpdate(e),this._$EO?.forEach(s=>s.hostUpdate?.()),this.update(e)):this._$EM()}catch(s){throw t=!1,this._$EM(),s}t&&this._$AE(e)}willUpdate(t){}_$AE(t){this._$EO?.forEach(e=>e.hostUpdated?.()),this.hasUpdated||(this.hasUpdated=!0,this.firstUpdated(t)),this.updated(t)}_$EM(){this._$AL=new Map,this.isUpdatePending=!1}get updateComplete(){return this.getUpdateComplete()}getUpdateComplete(){return this._$ES}shouldUpdate(t){return!0}update(t){this._$Eq&&=this._$Eq.forEach(e=>this._$ET(e,this[e])),this._$EM()}updated(t){}firstUpdated(t){}};x.elementStyles=[],x.shadowRootOptions={mode:"open"},x[P("elementProperties")]=new Map,x[P("finalized")]=new Map,ce?.({ReactiveElement:x}),(I.reactiveElementVersions??=[]).push("2.1.2");var pt=globalThis,At=r=>r,j=pt.trustedTypes,Et=j?j.createPolicy("lit-html",{createHTML:r=>r}):void 0,Ut="$lit$",y=`lit$${Math.random().toFixed(9).slice(2)}$`,zt="?"+y,de=`<${zt}>`,k=document,R=()=>k.createComment(""),U=r=>r===null||typeof r!="object"&&typeof r!="function",ht=Array.isArray,pe=r=>ht(r)||typeof r?.[Symbol.iterator]=="function",ot=`[ 	
\f\r]`,M=/<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g,Tt=/-->/g,Dt=/>/g,w=RegExp(`>|${ot}(?:([^\\s"'>=/]+)(${ot}*=${ot}*(?:[^ 	
\f\r"'\`<>=]|("|')|))|$)`,"g"),Pt=/'/g,Mt=/"/g,Ht=/^(?:script|style|textarea|title)$/i,ut=r=>(t,...e)=>({_$litType$:r,strings:t,values:e}),a=ut(1),Ce=ut(2),ke=ut(3),S=Symbol.for("lit-noChange"),l=Symbol.for("lit-nothing"),Rt=new WeakMap,C=k.createTreeWalker(k,129);function Ot(r,t){if(!ht(r)||!r.hasOwnProperty("raw"))throw Error("invalid template strings array");return Et!==void 0?Et.createHTML(t):t}var he=(r,t)=>{let e=r.length-1,s=[],i,o=t===2?"<svg>":t===3?"<math>":"",n=M;for(let c=0;c<e;c++){let d=r[c],h,m,u=-1,_=0;for(;_<d.length&&(n.lastIndex=_,m=n.exec(d),m!==null);)_=n.lastIndex,n===M?m[1]==="!--"?n=Tt:m[1]!==void 0?n=Dt:m[2]!==void 0?(Ht.test(m[2])&&(i=RegExp("</"+m[2],"g")),n=w):m[3]!==void 0&&(n=w):n===w?m[0]===">"?(n=i??M,u=-1):m[1]===void 0?u=-2:(u=n.lastIndex-m[2].length,h=m[1],n=m[3]===void 0?w:m[3]==='"'?Mt:Pt):n===Mt||n===Pt?n=w:n===Tt||n===Dt?n=M:(n=w,i=void 0);let $=n===w&&r[c+1].startsWith("/>")?" ":"";o+=n===M?d+de:u>=0?(s.push(h),d.slice(0,u)+Ut+d.slice(u)+y+$):d+y+(u===-2?c:$)}return[Ot(r,o+(r[e]||"<?>")+(t===2?"</svg>":t===3?"</math>":"")),s]},z=class r{constructor({strings:t,_$litType$:e},s){let i;this.parts=[];let o=0,n=0,c=t.length-1,d=this.parts,[h,m]=he(t,e);if(this.el=r.createElement(h,s),C.currentNode=this.el.content,e===2||e===3){let u=this.el.content.firstChild;u.replaceWith(...u.childNodes)}for(;(i=C.nextNode())!==null&&d.length<c;){if(i.nodeType===1){if(i.hasAttributes())for(let u of i.getAttributeNames())if(u.endsWith(Ut)){let _=m[n++],$=i.getAttribute(u).split(y),L=/([.?@])?(.*)/.exec(_);d.push({type:1,index:o,name:L[2],strings:$,ctor:L[1]==="."?at:L[1]==="?"?lt:L[1]==="@"?ct:E}),i.removeAttribute(u)}else u.startsWith(y)&&(d.push({type:6,index:o}),i.removeAttribute(u));if(Ht.test(i.tagName)){let u=i.textContent.split(y),_=u.length-1;if(_>0){i.textContent=j?j.emptyScript:"";for(let $=0;$<_;$++)i.append(u[$],R()),C.nextNode(),d.push({type:2,index:++o});i.append(u[_],R())}}}else if(i.nodeType===8)if(i.data===zt)d.push({type:2,index:o});else{let u=-1;for(;(u=i.data.indexOf(y,u+1))!==-1;)d.push({type:7,index:o}),u+=y.length-1}o++}}static createElement(t,e){let s=k.createElement("template");return s.innerHTML=t,s}};function A(r,t,e=r,s){if(t===S)return t;let i=s!==void 0?e._$Co?.[s]:e._$Cl,o=U(t)?void 0:t._$litDirective$;return i?.constructor!==o&&(i?._$AO?.(!1),o===void 0?i=void 0:(i=new o(r),i._$AT(r,e,s)),s!==void 0?(e._$Co??=[])[s]=i:e._$Cl=i),i!==void 0&&(t=A(r,i._$AS(r,t.values),i,s)),t}var nt=class{constructor(t,e){this._$AV=[],this._$AN=void 0,this._$AD=t,this._$AM=e}get parentNode(){return this._$AM.parentNode}get _$AU(){return this._$AM._$AU}u(t){let{el:{content:e},parts:s}=this._$AD,i=(t?.creationScope??k).importNode(e,!0);C.currentNode=i;let o=C.nextNode(),n=0,c=0,d=s[0];for(;d!==void 0;){if(n===d.index){let h;d.type===2?h=new H(o,o.nextSibling,this,t):d.type===1?h=new d.ctor(o,d.name,d.strings,this,t):d.type===6&&(h=new dt(o,this,t)),this._$AV.push(h),d=s[++c]}n!==d?.index&&(o=C.nextNode(),n++)}return C.currentNode=k,i}p(t){let e=0;for(let s of this._$AV)s!==void 0&&(s.strings!==void 0?(s._$AI(t,s,e),e+=s.strings.length-2):s._$AI(t[e])),e++}},H=class r{get _$AU(){return this._$AM?._$AU??this._$Cv}constructor(t,e,s,i){this.type=2,this._$AH=l,this._$AN=void 0,this._$AA=t,this._$AB=e,this._$AM=s,this.options=i,this._$Cv=i?.isConnected??!0}get parentNode(){let t=this._$AA.parentNode,e=this._$AM;return e!==void 0&&t?.nodeType===11&&(t=e.parentNode),t}get startNode(){return this._$AA}get endNode(){return this._$AB}_$AI(t,e=this){t=A(this,t,e),U(t)?t===l||t==null||t===""?(this._$AH!==l&&this._$AR(),this._$AH=l):t!==this._$AH&&t!==S&&this._(t):t._$litType$!==void 0?this.$(t):t.nodeType!==void 0?this.T(t):pe(t)?this.k(t):this._(t)}O(t){return this._$AA.parentNode.insertBefore(t,this._$AB)}T(t){this._$AH!==t&&(this._$AR(),this._$AH=this.O(t))}_(t){this._$AH!==l&&U(this._$AH)?this._$AA.nextSibling.data=t:this.T(k.createTextNode(t)),this._$AH=t}$(t){let{values:e,_$litType$:s}=t,i=typeof s=="number"?this._$AC(t):(s.el===void 0&&(s.el=z.createElement(Ot(s.h,s.h[0]),this.options)),s);if(this._$AH?._$AD===i)this._$AH.p(e);else{let o=new nt(i,this),n=o.u(this.options);o.p(e),this.T(n),this._$AH=o}}_$AC(t){let e=Rt.get(t.strings);return e===void 0&&Rt.set(t.strings,e=new z(t)),e}k(t){ht(this._$AH)||(this._$AH=[],this._$AR());let e=this._$AH,s,i=0;for(let o of t)i===e.length?e.push(s=new r(this.O(R()),this.O(R()),this,this.options)):s=e[i],s._$AI(o),i++;i<e.length&&(this._$AR(s&&s._$AB.nextSibling,i),e.length=i)}_$AR(t=this._$AA.nextSibling,e){for(this._$AP?.(!1,!0,e);t!==this._$AB;){let s=At(t).nextSibling;At(t).remove(),t=s}}setConnected(t){this._$AM===void 0&&(this._$Cv=t,this._$AP?.(t))}},E=class{get tagName(){return this.element.tagName}get _$AU(){return this._$AM._$AU}constructor(t,e,s,i,o){this.type=1,this._$AH=l,this._$AN=void 0,this.element=t,this.name=e,this._$AM=i,this.options=o,s.length>2||s[0]!==""||s[1]!==""?(this._$AH=Array(s.length-1).fill(new String),this.strings=s):this._$AH=l}_$AI(t,e=this,s,i){let o=this.strings,n=!1;if(o===void 0)t=A(this,t,e,0),n=!U(t)||t!==this._$AH&&t!==S,n&&(this._$AH=t);else{let c=t,d,h;for(t=o[0],d=0;d<o.length-1;d++)h=A(this,c[s+d],e,d),h===S&&(h=this._$AH[d]),n||=!U(h)||h!==this._$AH[d],h===l?t=l:t!==l&&(t+=(h??"")+o[d+1]),this._$AH[d]=h}n&&!i&&this.j(t)}j(t){t===l?this.element.removeAttribute(this.name):this.element.setAttribute(this.name,t??"")}},at=class extends E{constructor(){super(...arguments),this.type=3}j(t){this.element[this.name]=t===l?void 0:t}},lt=class extends E{constructor(){super(...arguments),this.type=4}j(t){this.element.toggleAttribute(this.name,!!t&&t!==l)}},ct=class extends E{constructor(t,e,s,i,o){super(t,e,s,i,o),this.type=5}_$AI(t,e=this){if((t=A(this,t,e,0)??l)===S)return;let s=this._$AH,i=t===l&&s!==l||t.capture!==s.capture||t.once!==s.once||t.passive!==s.passive,o=t!==l&&(s===l||i);i&&this.element.removeEventListener(this.name,this,s),o&&this.element.addEventListener(this.name,this,t),this._$AH=t}handleEvent(t){typeof this._$AH=="function"?this._$AH.call(this.options?.host??this.element,t):this._$AH.handleEvent(t)}},dt=class{constructor(t,e,s){this.element=t,this.type=6,this._$AN=void 0,this._$AM=e,this.options=s}get _$AU(){return this._$AM._$AU}_$AI(t){A(this,t)}};var ue=pt.litHtmlPolyfillSupport;ue?.(z,H),(pt.litHtmlVersions??=[]).push("3.3.3");var Nt=(r,t,e)=>{let s=e?.renderBefore??t,i=s._$litPart$;if(i===void 0){let o=e?.renderBefore??null;s._$litPart$=i=new H(t.insertBefore(R(),o),o,void 0,e??{})}return i._$AI(r),i};var mt=globalThis,f=class extends x{constructor(){super(...arguments),this.renderOptions={host:this},this._$Do=void 0}createRenderRoot(){let t=super.createRenderRoot();return this.renderOptions.renderBefore??=t.firstChild,t}update(t){let e=this.render();this.hasUpdated||(this.renderOptions.isConnected=this.isConnected),super.update(t),this._$Do=Nt(e,this.renderRoot,this.renderOptions)}connectedCallback(){super.connectedCallback(),this._$Do?.setConnected(!0)}disconnectedCallback(){super.disconnectedCallback(),this._$Do?.setConnected(!1)}render(){return S}};f._$litElement$=!0,f.finalized=!0,mt.litElementHydrateSupport?.({LitElement:f});var me=mt.litElementPolyfillSupport;me?.({LitElement:f});(mt.litElementVersions??=[]).push("4.2.2");var ft=new Map;function V(r){return r.locale?.language??r.language??"en"}function gt(r){r.retry&&clearTimeout(r.retry),r.retry=void 0;let t=r.hass.connection.subscribeMessage(e=>{r.data=e;for(let s of r.listeners)s(e)},{type:"soil_mate/cards/subscribe",language:r.language},{resubscribe:!1});r.stop=t,t.catch(()=>{r.stop===t&&(r.stop=void 0,r.listeners.size&&(r.retry=setTimeout(()=>gt(r),1e4)))})}function Lt(r){let t=r.stop;r.stop=void 0,t?.then(e=>e()).catch(()=>{})}function W(r,t){let e=V(r),s=ft.get(e);if(!s){let o={language:e,hass:r,listeners:new Set,onReady:()=>{Lt(o),gt(o)}};r.connection.addEventListener?.("ready",o.onReady),ft.set(e,o),s=o}let i=s;return i.hass=r,i.timer&&(clearTimeout(i.timer),i.timer=void 0),i.listeners.add(t),i.data&&t(i.data),!i.stop&&!i.retry&&gt(i),()=>{i.listeners.delete(t),!i.listeners.size&&(i.timer=setTimeout(()=>{i.listeners.size||(i.retry&&clearTimeout(i.retry),i.retry=void 0,Lt(i),i.hass.connection.removeEventListener?.("ready",i.onReady),ft.delete(e))},5e3))}}async function Bt(r,t,e){return(await r.callWS({type:"soil_mate/cards/action",key:t,action:e})).done}var _t=[{name:"plants",selector:{device:{integration:"soil_mate",multiple:!0}}}],Ft={"custom:soil-mate-tasks-card":()=>[{name:"title",selector:{text:{}}},..._t,{name:"show_why",default:!0,selector:{boolean:{}}},{name:"max_items",selector:{number:{min:0,max:50,mode:"box"}}}],"custom:soil-mate-upcoming-card":()=>[{name:"title",selector:{text:{}}},..._t,{name:"days",default:7,selector:{number:{min:1,max:14,mode:"slider"}}}],"custom:soil-mate-plants-card":r=>[{name:"title",selector:{text:{}}},..._t,{name:"columns",selector:{number:{min:0,max:6,mode:"box"}}},{name:"hide_photo",selector:{boolean:{}}},{name:"on_click",default:"more_info",selector:{select:{mode:"list",options:[{value:"expand",label:r.on_click_expand??"Show the details below the tile"},{value:"more_info",label:r.on_click_more_info??"Open Home Assistant's dialog"}]}}}],"custom:soil-mate-plant-card":r=>[{name:"plant",required:!0,selector:{device:{integration:"soil_mate"}}},{name:"display",selector:{select:{mode:"list",options:[{value:"full",label:r.display_full??"Full"},{value:"compact",label:r.display_compact??"Compact"}]}}},{name:"show_bars",default:!0,selector:{boolean:{}}},{name:"show_facts",default:!0,selector:{boolean:{}}},{name:"show_tasks",default:!0,selector:{boolean:{}}},{name:"hide_photo",selector:{boolean:{}}},{name:"hide_species",selector:{boolean:{}}}]},q=class extends f{static{this.properties={hass:{attribute:!1},_config:{state:!0},_data:{state:!0}}}setConfig(t){this._config=t}disconnectedCallback(){super.disconnectedCallback(),this._stop?.(),this._stop=void 0}updated(){!this._stop&&this.hass&&(this._stop=W(this.hass,t=>this._data=t))}render(){if(!this.hass||!this._config)return a``;let t=this._data?.texts??{},e=(Ft[String(this._config.type)]??Ft["custom:soil-mate-tasks-card"])(t),s=Object.fromEntries(e.map(i=>[i.name,this._config[i.name]??i.default]));return a`<ha-form
      .hass=${this.hass}
      .data=${{...this._config,...s}}
      .schema=${e}
      .computeLabel=${i=>t[`editor_${i.name}`]??i.name}
      @value-changed=${this._changed}
    ></ha-form>`}_changed(t){t.stopPropagation();let e={type:this._config?.type};for(let[s,i]of Object.entries(t.detail.value))s==="type"||i===""||i===void 0||Array.isArray(i)&&!i.length||(e[s]=i);this._config=e,this.dispatchEvent(new CustomEvent("config-changed",{detail:{config:e},bubbles:!0,composed:!0}))}};function fe(r){return r?Array.isArray(r)?r.filter(Boolean):[r]:[]}function vt(r,t){let e=fe(r.plants);return!e.length||t.some(s=>s!==null&&e.includes(s))}function It(r,t){return(r.plants??[]).filter(e=>vt(t,[e.device_id]))}function jt(r,t){return(r.tasks??[]).filter(e=>vt(t,e.device_ids))}function Vt(r,t,e){let s=ge(r.today??K(),e);return(r.upcoming??[]).filter(i=>i.date<=s&&vt(t,i.device_ids))}function p(r,t,e={}){return(r?.texts[t]??t).replace(/\{(\w+)\}/g,(i,o)=>o in e?String(e[o]):i)}function Wt(r,t){let e=new Intl.PluralRules(r.language).select(t);return p(r,e==="one"?"tasks_one":e==="few"?"tasks_few":"tasks_many",{count:t})}function qt(r,t,e){if(!t)return;let s=t.includes(".")?e?.entities?.[t]?.device_id??void 0:t;return r.plants?.find(i=>s!==void 0&&i.device_id===s||i.id===t)}function Kt(r,t){if(t.level==="unknown")return p(r,"fertilizer_unknown");if(t.resting&&t.level!=="ok")return p(r,"fertilizer_resting");let e=[];if(t.level!=="empty"&&t.days_left!==null){let s=new Intl.PluralRules(r.language).select(t.days_left),i=s==="one"?"fertilizer_left_one":s==="few"?"fertilizer_left_few":"fertilizer_left_many";e.push(p(r,i,{count:t.days_left}))}return t.ec==="used"&&e.push(p(r,"fertilizer_with_ec")),e.length?e.join(" \xB7 "):null}function K(){return xt(new Date)}function xt(r){let t=e=>String(e).padStart(2,"0");return`${r.getFullYear()}-${t(r.getMonth()+1)}-${t(r.getDate())}`}function ge(r,t){let[e,s,i]=r.split("-").map(Number);return xt(new Date(e,s-1,i+t))}function $t(r,t){let[e,s,i]=r.split("-").map(Number),[o,n,c]=t.split("-").map(Number);return Math.round((Date.UTC(o,n-1,c)-Date.UTC(e,s-1,i))/864e5)}function Yt(r,t){let e=new Intl.RelativeTimeFormat(r,{numeric:"auto"});return Math.abs(t)>=60?e.format(Math.round(t/30.44),"month"):e.format(t,"day")}function Y(r,t){return Yt(r.language,Math.max(0,$t(r.today??K(),t)))}function Jt(r,t){let e=xt(new Date(t));return Yt(r.language,-Math.max(0,$t(e,r.today??K())))}function Zt(r,t){let e=$t(r.today??K(),t),[s,i,o]=t.split("-").map(Number),n=e===1?new Intl.RelativeTimeFormat(r.language,{numeric:"auto"}).format(1,"day"):new Intl.DateTimeFormat(r.language,{weekday:"long",day:"numeric",month:"long"}).format(new Date(s,i-1,o));return n.charAt(0).toLocaleUpperCase(r.language)+n.slice(1)}function O(r,t){return t.next?p(r,t.next.kind==="check"?"check_next":"water_next",{when:Y(r,t.next.date)}):null}function Gt(r,t){return t.threshold===null||!t.threshold_kind?null:p(r,`threshold_${t.threshold_kind}`,{threshold:t.threshold})}function Qt(r){let t=new Map;for(let e of r){let s=t.get(e.date)??[];s.push(e),t.set(e.date,s)}return[...t.entries()]}function J(r,t=null){return t==="wet_too_long"?"mdi:water-alert":_e[r]??"mdi:checkbox-marked-circle-outline"}var _e={water:"mdi:water",check_soil:"mdi:gesture-tap",fertilize:"mdi:bottle-tonic-outline",mist:"mdi:spray",clean:"mdi:leaf",repot:"mdi:pot-mix",prune:"mdi:content-cut",rotate:"mdi:rotate-right",custom:"mdi:checkbox-marked-circle-outline",air:"mdi:water-percent-alert",temperature:"mdi:thermometer-alert",check_pests:"mdi:bug-outline"};function N(r,t,e){return e<=t?0:Math.min(100,Math.max(0,(r-t)/(e-t)*100))}function Xt(r){if(r===void 0)return null;let t=Number.parseFloat(r);return Number.isFinite(t)?t:null}function te(r,t){return new Intl.NumberFormat(r,{maximumFractionDigits:1}).format(t)}var ve=2e3,g=class extends f{constructor(){super(...arguments);this._open=new Set;this._saved=new Map;this._shown=[]}static{this.properties={hass:{attribute:!1},_config:{state:!0},_data:{state:!0},_open:{state:!0},_saved:{state:!0}}}setConfig(e){this._config={...e}}connectedCallback(){super.connectedCallback(),this._listen()}disconnectedCallback(){super.disconnectedCallback(),this._stop?.(),this._stop=void 0}updated(e){!e.has("hass")||!this.hass||(this._stop&&V(this.hass)!==this._language&&(this._stop(),this._stop=void 0),this._listen())}_listen(){this._stop||!this.hass||!this.isConnected||(this._language=V(this.hass),this._stop=W(this.hass,e=>{this._data=e}))}moreInfo(e){e&&this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:e},bubbles:!0,composed:!0}))}message(e){return a`<ha-card><div class="message">${p(this._data,e)}</div></ha-card>`}withSaved(e){let s=new Map(e.map(o=>[o.key,o])),i=[];for(let o of this._shown)s.has(o.key)?i.push(s.get(o.key)):this._saved.has(o.key)&&i.push(o);for(let o of e)i.includes(o)||i.push(o);return this._shown=i,i}renderTask(e,s,i=!0){let o=this._data,n=this._saved.get(e.key);if(n)return a`<div class="task saved ${n.outcome}">
        <ha-icon icon=${n.outcome==="failed"?"mdi:alert-circle-outline":"mdi:check"}></ha-icon>
        <span>${p(o,n.outcome==="saved"?"saved":n.outcome==="gone"?"already_done":"not_saved",{button:n.label,target:n.target})}</span>
      </div>`;let c=this._open.has(e.key),d=i?e.why:null;return a`<div class="task ${e.level}">
      <div class="icon"><ha-icon .icon=${J(e.type,e.reason)}></ha-icon></div>
      <div class="what">
        <div class="action">${s?`${e.action}: ${e.target}`:e.action}</div>
        ${d?a`<div class="meta">${d}</div>`:l}
      </div>
      ${e.description?a`<button
            class="more"
            aria-expanded=${c?"true":"false"}
            title=${p(o,"details")}
            aria-label=${p(o,"details")}
            @click=${()=>this._toggle(e.key)}
          >
            <ha-icon icon="mdi:chevron-down"></ha-icon>
          </button>`:a`<span></span>`}
      ${c&&e.description?a`<div class="details">${e.description}</div>`:l}
      <div class="buttons">
        ${e.buttons.map(h=>a`<button class="btn ${h.primary?"primary":"secondary"}" @click=${()=>this._press(e,h)}>
              ${h.primary?a`<ha-icon icon="mdi:check"></ha-icon>`:l}${h.label}
            </button>`)}
      </div>
    </div>`}_toggle(e){let s=new Set(this._open);s.has(e)?s.delete(e):s.add(e),this._open=s}async _press(e,s){if(!this.hass)return;let i=o=>{let n=new Map(this._saved);n.set(e.key,{outcome:o,label:s.label,target:e.target}),this._saved=n};i("saved");try{i(await Bt(this.hass,e.key,s.action)?"saved":"gone")}catch{i("failed")}finally{setTimeout(()=>{let o=new Map(this._saved);o.delete(e.key),this._saved=o},ve)}}},b=v`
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
`;var Z=v`
  .plant .head {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 14px;
    padding: 16px 16px 8px;
    align-items: center;
    cursor: pointer;
  }
  .plant .photo {
    width: 88px;
    height: 88px;
    border-radius: 12px;
    --mdc-icon-size: 40px;
  }
  .plant.compact .photo {
    width: 56px;
    height: 56px;
    --mdc-icon-size: 28px;
  }
  .plant .name {
    font-size: 18px;
  }
  .plant .species {
    color: var(--sm-muted);
    font-style: italic;
    font-size: 13px;
  }
  .plant .head .chip {
    margin-top: 6px;
  }
  .plant .bars {
    display: grid;
    gap: 10px;
    padding: 6px 16px 8px;
  }
  .plant .bar-row {
    display: grid;
    grid-template-columns: 22px minmax(0, 1fr) 64px;
    gap: 4px 10px;
    align-items: center;
    cursor: pointer;
    --mdc-icon-size: 20px;
  }
  .plant .bar-row ha-icon {
    color: var(--sm-muted);
  }
  .plant .bar {
    height: 8px;
    border-radius: 4px;
    background: var(--sm-soft);
    position: relative;
  }
  .plant .fill,
  .plant .range {
    position: absolute;
    top: 0;
    bottom: 0;
    border-radius: 4px;
  }
  .plant .range {
    background: color-mix(in srgb, var(--sm-ok) 22%, transparent);
  }
  .plant .mark {
    position: absolute;
    top: -4px;
    bottom: -4px;
    width: 2px;
    background: var(--primary-text-color);
    opacity: 0.55;
  }
  .plant .dot {
    position: absolute;
    top: -3px;
    width: 14px;
    height: 14px;
    margin-left: -7px;
    border-radius: 50%;
    border: 2px solid var(--card-background-color, #fff);
    box-sizing: border-box;
  }
  .plant .value {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .plant .note {
    grid-column: 2 / 4;
    color: var(--sm-muted);
    font-size: 12px;
  }
  .plant .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    padding: 4px 16px 12px;
    color: var(--sm-muted);
    font-size: 13px;
  }
  .plant .facts b {
    color: var(--primary-text-color);
    font-weight: 500;
  }
  .plant .tasks {
    border-top: 1px solid var(--sm-line);
  }
`,T=class extends g{renderDetails(t,e={}){let s=this._data,i=e.compact??!1,o=e.showTasks===!1?[]:(s.tasks??[]).filter(c=>c.plant_ids.includes(t.id)),n=this.withSaved(o);return a`<div class="head" @click=${()=>this.moreInfo(t.status_entity)}>
        ${e.hidePhoto?a`<span></span>`:t.photo?a`<div class="photo" style="background-image: url('${t.photo.url}')"></div>`:a`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`}
        <div>
          <div class="name">${e.name||t.name}</div>
          ${i||e.hideSpecies||!t.species?l:a`<div class="species">${t.species}</div>`}
          <span class="chip ${t.level}">${t.status_label}</span>
        </div>
      </div>
      ${e.showBars===!1?l:this._bars(t,i)}
      ${i||e.showFacts===!1?l:this._facts(t)}
      ${n.length?a`<div class="tasks">${n.map(c=>this.renderTask(c,!1))}</div>`:l}`}_bars(t,e){let s=this._data,i=[];if(t.moisture!==null){let o=t.level==="critical"?"--sm-critical":t.level==="warning"?"--sm-warning":"--sm-info";i.push(this._row("mdi:water",p(s,"soil_moisture"),`${t.moisture}%`,a`<span class="fill" style="width: ${t.moisture}%; background: var(${o})"></span>
            ${t.threshold!==null?a`<span class="mark" style="left: ${t.threshold}%"></span>`:l}`,e?null:Gt(s,t),t.status_entity))}if(!e)for(let o of t.bars)i.push(this._airBar(o));if(!e&&t.fertilizer&&i.push(this._fertilizerBar(t)),!i.length&&!t.has_sensor){let o=O(s,t);return a`<div class="facts">${p(s,"no_sensor")}${o?a` · <b>${o}</b>`:l}</div>`}return a`<div class="bars">${i}</div>`}_fertilizerBar(t){let e=this._data,s=t.fertilizer,o=s.resting&&s.level!=="ok"?"--sm-muted":s.level==="ok"?"--sm-ok":s.level==="low"?"--sm-warning":"--sm-critical",n=Math.round((s.share??0)*100),c=Kt(e,s);return this._row(s.kind==="long_acting"?"mdi:pin-outline":"mdi:bottle-tonic-outline",p(e,"fertilizer"),"",a`${s.share!==null?a`<span class="fill" style="width: ${n}%; background: var(${o})"></span>`:l}`,`${p(e,"fertilizer")}: ${s.label}${c?` \xB7 ${c}`:""}`,s.entity_id??null)}_airBar(t){let e=this._data,s=Xt(this.hass?.states[t.entity_id]?.state),i=t.min??null,o=t.max??null;if(t.kind==="air_temperature"){let c=(i??15)-10,d=(o??30)+10,h=s!==null&&(i===null||s>=i)&&(o===null||s<=o);return this._row("mdi:thermometer",p(e,"air_temperature"),s===null?"\u2013":`${te(e.language,s)} \xB0C`,a`${i!==null&&o!==null?a`<span class="range" style="left: ${N(i,c,d)}%; width: ${N(o,c,d)-N(i,c,d)}%"></span>`:l}
        ${s!==null?a`<span class="dot" style="left: ${N(s,c,d)}%; background: var(${h?"--sm-ok":"--sm-warning"})"></span>`:l}`,i!==null&&o!==null?p(e,"range",{min:i,max:`${o} \xB0C`}):null,t.entity_id)}let n=s!==null&&(i===null||s>=i);return this._row("mdi:water-percent",p(e,"air_humidity"),s===null?"\u2013":`${Math.round(s)}%`,a`${i!==null?a`<span class="range" style="left: ${i}%; width: ${100-i}%"></span>`:l}
      ${s!==null?a`<span class="fill" style="width: ${Math.min(100,s)}%; background: var(${n?"--sm-ok":"--sm-warning"})"></span>`:l}`,i!==null?p(e,"range_from",{min:`${i}%`}):null,t.entity_id)}_row(t,e,s,i,o,n){return a`<div class="bar-row" title=${e} @click=${()=>this.moreInfo(n)}>
      <ha-icon .icon=${t}></ha-icon>
      <div class="bar">${i}</div>
      <span class="value">${s}</span>
      ${o?a`<span class="note">${o}</span>`:l}
    </div>`}_facts(t){let e=this._data,s=[];t.last_watered&&s.push([p(e,"last_watered"),Jt(e,t.last_watered)]),t.next_fertilizing&&s.push([p(e,"fertilizer"),Y(e,t.next_fertilizing)]),t.next_repotting&&s.push([p(e,"repotting"),Y(e,t.next_repotting)]);let i=t.has_sensor?O(e,t):null;return!s.length&&!i?l:a`<div class="facts">
      ${i?a`<span><b>${i}</b></span>`:l}
      ${s.map(([o,n])=>a`<span>${o}: <b>${n}</b></span>`)}
    </div>`}};var G=class extends T{static{this.styles=[b,Z]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(t){return{type:"custom:soil-mate-plant-card"}}getCardSize(){return this._config?.display==="compact"?3:6}_plant(){return this._data?qt(this._data,this._config?.plant,this.hass):void 0}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message("not_set_up");if(!e.plant)return this.message("choose_plant");let s=this._plant();if(!s)return this.message("plant_missing");let i=e.display==="compact";return a`<ha-card class="plant ${i?"compact":""}">
      ${this.renderDetails(s,{name:e.name,compact:i,showBars:e.show_bars,showFacts:e.show_facts,showTasks:e.show_tasks,hidePhoto:e.hide_photo,hideSpecies:e.hide_species})}
    </ha-card>`}};var Q=class extends T{constructor(){super(...arguments);this._scroll=!1}static{this.properties={...g.properties,_expanded:{state:!0}}}static{this.styles=[b,Z,v`
      .tiles {
        display: grid;
        grid-template-columns: repeat(var(--sm-columns, auto-fill), minmax(118px, 1fr));
        /* The full-width details follow the tile; the tiles after it fill its row first. */
        grid-auto-flow: row dense;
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
      .tile[aria-expanded="true"] {
        border-color: var(--primary-color);
        box-shadow: 0 0 0 1px var(--primary-color);
      }
      .tile .photo {
        aspect-ratio: 4 / 3;
        --mdc-icon-size: 32px;
      }
      .body {
        padding: 8px 10px 10px;
      }
      .tile .name {
        font-weight: 500;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .tile .chip {
        margin: 4px 0 2px;
        max-width: 100%;
        box-sizing: border-box;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .tile .bar {
        height: 5px;
        border-radius: 3px;
        background: var(--sm-soft);
        position: relative;
        margin: 5px 0 3px;
      }
      .tile .bar span {
        position: absolute;
        inset: 0 auto 0 0;
        border-radius: 3px;
        background: var(--sm-info);
      }
      .tile .bar i {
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
      .panel {
        grid-column: 1 / -1;
        position: relative;
        border: 1px solid var(--primary-color);
        border-radius: 10px;
        overflow: hidden;
        scroll-margin: 8px;
      }
      .panel .head {
        padding-right: 52px;
      }
      .close {
        position: absolute;
        top: 6px;
        right: 6px;
        border: 0;
        background: none;
        color: var(--sm-muted);
        width: 40px;
        height: 40px;
        border-radius: 50%;
        cursor: pointer;
        display: grid;
        place-items: center;
      }
      .close:hover {
        background: var(--sm-soft);
      }
      .footer {
        color: var(--sm-muted);
        font-size: 11px;
        padding: 0 16px 12px;
      }
    `]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-plants-card",on_click:"expand"}}getCardSize(){return 1+Math.ceil((this._data?.plants?.length??2)/3)*3}render(){let e=this._data,s=this._config;if(!e||!s)return a`<ha-card></ha-card>`;if(e.error)return this.message("not_set_up");let i=It(e,s),o=!s.hide_photo,n=s.columns?`--sm-columns: ${s.columns}`:"";return a`<ha-card>
      <div class="header"><h2>${s.title||p(e,"plants_title")}</h2></div>
      <div class="tiles" style=${n}>
        ${i.map(c=>a`${this._tile(c,o)}${this._expanded===c.id?this._panel(c,o):l}`)}
      </div>
      ${o&&i.some(c=>c.photo)?a`<div class="footer">${p(e,"photos")}</div>`:l}
    </ha-card>`}updated(e){if(super.updated(e),!this._scroll)return;this._scroll=!1,this.shadowRoot?.querySelector(".panel")?.scrollIntoView?.({block:"nearest",behavior:"smooth"})}_click(e){if(this._config?.on_click!=="expand"){this.moreInfo(e.status_entity);return}this._expanded=this._expanded===e.id?void 0:e.id,this._scroll=this._expanded!==void 0}_panel(e,s){let i=this._data;return a`<div class="panel plant" id="details-${e.id}">
      ${this.renderDetails(e,{hidePhoto:!s})}
      <button
        class="close"
        title=${p(i,"close")}
        aria-label=${p(i,"close")}
        @click=${()=>this._expanded=void 0}
      >
        <ha-icon icon="mdi:chevron-up"></ha-icon>
      </button>
    </div>`}_tile(e,s){let i=this._data,o=O(i,e),n=this._config?.on_click==="expand";return a`<button
      class="tile"
      aria-expanded=${n?this._expanded===e.id?"true":"false":l}
      aria-controls=${n&&this._expanded===e.id?`details-${e.id}`:l}
      @click=${()=>this._click(e)}
    >
      ${s?e.photo?a`<div class="photo" style="background-image: url('${e.photo.url}')"></div>`:a`<div class="photo"><ha-icon icon="mdi:sprout"></ha-icon></div>`:l}
      <div class="body">
        <div class="name">${e.name}</div>
        <span class="chip ${e.level}">${e.status_label}</span>
        ${e.moisture!==null?a`<div class="bar">
              <span style="width: ${e.moisture}%"></span>
              ${e.threshold!==null?a`<i style="left: ${e.threshold}%"></i>`:l}
            </div>`:l}
        <div class="line">
          ${[e.moisture!==null?`${e.moisture}%`:e.has_sensor?null:p(i,"no_sensor"),o].filter(Boolean).join(" \xB7 ")}
        </div>
      </div>
    </button>`}};var X=class extends g{static{this.styles=b}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-tasks-card"}}getCardSize(){return 1+(this._data?.tasks?.length??1)*2}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message(t.error==="not_set_up"?"not_set_up":t.error);let s=jt(t,e),i=s.length;e.max_items&&(s=s.slice(0,e.max_items));let o=this.withSaved(s);return a`<ha-card>
      <div class="header">
        <h2>${e.title||p(t,"tasks_title")}</h2>
        ${i?a`<span class="count">${Wt(t,i)}</span>`:l}
      </div>
      ${o.length?a`<div>${o.map(n=>this.renderTask(n,!0,e.show_why!==!1))}</div>`:a`<div class="empty"><ha-icon icon="mdi:check-circle-outline"></ha-icon>${p(t,"nothing_to_do")}</div>`}
    </ha-card>`}};var tt=class extends g{static{this.styles=[b,v`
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
    `]}static getConfigElement(){return document.createElement("soil-mate-card-editor")}static getStubConfig(){return{type:"custom:soil-mate-upcoming-card"}}getCardSize(){return 1+Math.min(8,this._data?.upcoming?.length??1)}render(){let t=this._data,e=this._config;if(!t||!e)return a`<ha-card></ha-card>`;if(t.error)return this.message("not_set_up");let s=Math.min(14,Math.max(1,e.days??7)),i=Qt(Vt(t,e,s));return a`<ha-card>
      <div class="header"><h2>${e.title||p(t,"upcoming_title")}</h2></div>
      ${i.length?a`<div class="list">
            ${i.map(([o,n])=>a`<div class="day">${Zt(t,o)}</div>
                ${n.map(c=>a`<div class="row">
                    <span class="dot"><ha-icon .icon=${J(c.type)}></ha-icon></span>
                    <span>${c.action}: ${c.target}</span>
                  </div>`)}`)}
          </div>`:a`<div class="empty">${p(t,"nothing_coming")}</div>`}
    </ha-card>`}};var xe=[["soil-mate-tasks-card",X,"Soil Mate: tasks","What to do for the plants, with buttons."],["soil-mate-upcoming-card",tt,"Soil Mate: coming up","Care coming up in the next days."],["soil-mate-plants-card",Q,"Soil Mate: plants","Tiles with photo, status and moisture."],["soil-mate-plant-card",G,"Soil Mate: plant","One plant: status, bars and its tasks."]];function ee(r,t){customElements.get(r)||customElements.define(r,t)}ee("soil-mate-card-editor",q);var et=window;et.customCards=et.customCards??[];for(let[r,t,e,s]of xe)ee(r,t),et.customCards.some(i=>i.type===r)||et.customCards.push({type:r,name:e,description:s,preview:!0,documentationURL:"https://github.com/rumil/soil-mate#cards"});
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
