import Navigation from './navigation';
import { Heading, Text, Box, Divider, Flex, Image } from '@chakra-ui/react';
import { sitemapDictionary } from '../../data/sitemap';

import style from './pagehaeder.module.css';

export default function PageHeader ({ options }) {
  const title = sitemapDictionary[options?.slug] || options?.title;

  return (<div className={style.header}>
        <Heading style={{ 'color': '#494949' }}>{title}</Heading>
        <div className={style.navContainer}>
          <Navigation bg='white' filter={ options?.filter } slug={ options?.slug } />
        </div>
        { options?.description && <Divider mt='60px' mb='60px' h='1px' bg='gray' /> }
        { options?.description && !options?.image &&
          <Box w='100%'>
            <Text fontSize='l'>{options?.description}</Text>
          </Box>
        }
        { options?.description && options?.image &&
          <Flex direction={{ base: 'column', md: 'row' }} gap='40px' align={{ base: 'center', md: 'flex-start' }}>
            <Box flex='1'>
              <Text fontSize='l'>{options.description}</Text>
            </Box>
            <figure className={style.headerFigure}>
              <Image
                src={options.image.src}
                alt={options.image.alt || ''}
                className={style.headerImg}
              />
              { options.image.caption &&
                <figcaption className={style.headerCaption}>{options.image.caption}</figcaption>
              }
            </figure>
          </Flex>
        }
        <Divider mt='60px' mb='60px' h='1px' bg='gray' />
      </div>
  )
}