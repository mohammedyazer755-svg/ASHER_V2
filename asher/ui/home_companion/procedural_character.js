// Original ASHER geometry. No downloads, tracking, or external avatar service.
import * as THREE from 'three';
export function createCharacter(kind = 'male') {
  const female = kind === 'female';
  const scene = new THREE.Group();
  const bones = {};
  const color = female ? 0xb4a0ff : 0x64ddd2;
  const mat = (c, metalness = 0, roughness = .55) => new THREE.MeshStandardMaterial({color:c, metalness, roughness});
  const skin = mat(female ? 0xc99478 : 0xb77f63, .02, .72);
  const suit = mat(0x202c3e, .2, .62), panel = mat(0x40536b, .24, .56);
  const hair = mat(0x16171f, .08, .7), white = mat(0xeaf0ef), iris = mat(color,.4,.2);
  const glow = new THREE.MeshStandardMaterial({color, emissive:color, emissiveIntensity:.25, roughness:.32});
  const dark = mat(0x18212e), lip = mat(0x79463c);
  function ell(parent, material, size, pos) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(1,32,24), material);
    m.scale.set(...size); m.position.set(...pos); parent.add(m); return m;
  }
  function joint(name, parent, pos) {
    const g = new THREE.Group(); g.position.set(...pos); parent.add(g); bones[name]=g; return g;
  }
  function capsule(parent, material, radius, length, pos) {
    const m=new THREE.Mesh(new THREE.CapsuleGeometry(radius,length,8,24), material);m.position.set(...pos);parent.add(m);return m;
  }
  // Articulated silhouette with fitted jacket, shoulder panels and luminous piping.
  const spine=joint('spine',scene,[0,.93,0]);
  ell(spine,suit,[female?.205:.235,.32,.13],[0,.13,0]);
  ell(spine,panel,[.20,.15,.135],[0,-.035,0]);
  const chest=joint('chest',spine,[0,.30,0]);
  ell(chest,suit,[female?.245:.285,.19,.145],[0,-.02,0]);
  const zipper=capsule(chest,glow,.008,.29,[0,-.025,.141]);
  const badge=ell(chest,glow,[.025,.025,.008],[.11,.02,.143]);
  for (const side of [-1,1]) {
    const hip=joint(side<0?'leftUpperLeg':'rightUpperLeg',scene,[side*.115,.90,0]);
    capsule(hip,suit,.088,.29,[0,-.21,0]);
    const knee=joint(side<0?'leftLowerLeg':'rightLowerLeg',hip,[0,-.42,0]);
    capsule(knee,suit,.065,.24,[0,-.15,0]);
    ell(knee,panel,[.075,.07,.075],[0,.015,.018]);
    ell(knee,dark,[.088,.055,.15],[0,-.32,.048]);
    ell(knee,glow,[.074,.008,.105],[0,-.355,.06]);
    const arm=joint(side<0?'leftUpperArm':'rightUpperArm',chest,[side*(female?.25:.285),.01,0]);
    arm.rotation.z=side*.10;
    ell(arm,panel,[.085,.09,.09],[0,-.02,0]);
    capsule(arm,suit,.060,.19,[0,-.15,0]);
    const lower=joint(side<0?'leftLowerArm':'rightLowerArm',arm,[side*.025,-.31,0]);
    capsule(lower,suit,.046,.17,[0,-.095,0]);
    capsule(lower,glow,.049,.005,[0,-.185,0]);
    ell(lower,skin,[.047,.07,.032],[0,-.265,.004]);
    ell(lower,skin,[.026,.039,.029],[-side*.037,-.244,.019]);
  }
  const neck=joint('neck',chest,[0,.17,0]);
  capsule(neck,skin,.056,.08,[0,.015,0]);
  const head=joint('head',neck,[0,.20,0]);
  ell(head,skin,[female?.139:.15,.187,.139],[0,0,0]);
  ell(head,skin,[.10,.09,.103],[0,-.105,.037]);
  for(const side of [-1,1]) {
    ell(head,skin,[.026,.045,.029],[side*.146,-.007,0]);
    ell(head,white,[.040,.021,.012],[side*.057,.022,.127]);
    ell(head,iris,[.017,.018,.009],[side*.056,.022,.139]);
    ell(head,dark,[.008,.012,.005],[side*.056,.022,.146]);
    ell(head,white,[.004,.005,.003],[side*.051,.028,.151]);
    const brow=ell(head,hair,[.042,.009,.009],[side*.057,.063,.128]);brow.rotation.z=side*-.08;
  }
  ell(head,skin,[.021,.035,.028],[0,-.009,.141]);
  const mouth=ell(head,dark,[.040,.004,.011],[0,-.075,.133]);
  const lowerLip=ell(head,lip,[.039,.006,.011],[0,-.083,.139]);
  const upperLip=ell(head,lip,[.041,.006,.010],[0,-.070,.139]);
  // Hair cap and shaped locks. Female bob has a back shell, leaving the face open.
  ell(head,hair,[.151,.110,.145],[0,.121,-.027]);
  if(female) {
    ell(head,hair,[.16,.19,.093],[0,.012,-.102]);
    for(const side of [-1,1]) ell(head,hair,[.032,.16,.062],[side*.132,.005,-.008]);
    const fringe=ell(head,hair,[.10,.050,.041],[-.047,.123,.098]);fringe.rotation.z=-.30;
    for(const side of [-1,1]) ell(head,glow,[.009,.019,.009],[side*.151,-.043,.016]);
  } else {
    const swept=ell(head,hair,[.137,.065,.09],[.009,.172,.047]);swept.rotation.z=.15;
    ell(head,hair,[.026,.09,.080],[-.135,.070,-.025]);
    ell(head,hair,[.026,.075,.080],[.135,.080,-.025]);
  }
  const lids=[];
  for(const side of [-1,1]) {
    const lid=ell(head,skin,[.041,.0001,.015],[side*.057,.022,.145]);lids.push(lid);
  }
  let mouthValue=0,blink=0;
  const values={};
  return {
    scene, userData:{procedural:true, mouth},
    humanoid:{getNormalizedBoneNode:name=>bones[name]},
    expressionManager:{setValue(name,value){values[name]=Math.max(0,Math.min(1,value));}},
    update(dt){
      mouthValue = values.aa > 0 ? THREE.MathUtils.damp(mouthValue,values.aa,22,dt) : 0;
      blink=values.blink||0;
      mouth.scale.y=.004+mouthValue*.025;
      lowerLip.position.y=-.083-mouthValue*.03;
      for(const lid of lids) lid.scale.y=.0001+blink*.024;
    },
  };
}
